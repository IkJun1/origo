"""Mass-conservative 2D overland water routing with weir-like gravity flux.
Free-surface shallow routing, not incompressible 3D Navier-Stokes/CFD.
Surface h and bed are meters, dx is m, dt s.
"""
from __future__ import annotations
import numpy as np
from dataclasses import dataclass
from systema.units import G, nonnegative, positive

@dataclass
class SurfaceWater:
    depth:np.ndarray
    terrain:np.ndarray
    dx:float=1.
    flow_coeff:float=.45
    def __post_init__(self):
        self.depth=np.array(self.depth,dtype=np.float64)
        self.terrain=np.array(self.terrain,dtype=np.float64)
        if self.depth.shape!=self.terrain.shape or self.depth.ndim!=2 or self.dx<=0:raise ValueError('invalid water grid')
        if (not np.isfinite(self.depth).all() or not np.isfinite(self.terrain).all()
            or np.any(self.depth<0)):raise ValueError('water grid must be finite with nonnegative depth')
        self.dx=positive(self.dx,'water cell spacing')
        self.flow_coeff=nonnegative(self.flow_coeff,'water flow coefficient')
    @classmethod
    def flat(cls,rows,cols,dx=1.):return cls(np.zeros((rows,cols)),np.zeros((rows,cols)),dx)
    @property
    def volume_m3(self):return float(self.depth.sum()*self.dx**2)
    def rain(self,rate_m_s,dt):
        if isinstance(rate_m_s,(bool,np.bool_)) or isinstance(dt,(bool,np.bool_)):
            raise ValueError('rain rate and duration must be physical values')
        rate_m_s=nonnegative(rate_m_s,'rain rate');dt=nonnegative(dt,'rain duration')
        candidate=self.depth+rate_m_s*dt
        if not np.isfinite(candidate).all():raise ValueError('rain would overflow water depth')
        self.depth[:]=candidate
    def step(self,dt:float,*,return_flux=False):
        """Donor-limited face flux keeps exact discrete water conservation in closed domains.
        Intended for overland flow, not waves or hydraulic shocks.
        """
        if isinstance(dt,(bool,np.bool_)):
            raise ValueError('water duration must be a finite physical duration')
        dt=nonnegative(dt,'water duration')
        if dt==0:
            if return_flux:
                return dict(x=np.zeros((self.depth.shape[0]-1,self.depth.shape[1])),
                            y=np.zeros((self.depth.shape[0],self.depth.shape[1]-1)))
            return
        surface=self.terrain+self.depth
        # face flux m^3 per second, oriented positive in +i or +j
        def face(a,b):
            difference=a-b
            upstream=np.where(difference>=0,a,b)
            downstream=np.where(difference>=0,b,a)
            # hydraulic head difference controls overland discharge
            delta=np.abs(difference)
            q=self.flow_coeff*self.dx*np.sqrt(2*G*delta)*np.minimum(delta,np.maximum(upstream-downstream,0.))
            return np.sign(difference)*q
        qx=face(surface[:-1,:],surface[1:,:])
        qy=face(surface[:,:-1],surface[:,1:])
        # cells cannot export more volume than they have, scaled uniformly per donor
        out=np.zeros_like(self.depth)
        out[:-1,:]+=np.maximum(qx,0)*dt
        out[1:,:]+=np.maximum(-qx,0)*dt
        out[:,:-1]+=np.maximum(qy,0)*dt
        out[:,1:]+=np.maximum(-qy,0)*dt
        available=self.depth*self.dx**2
        scale=np.minimum(1.,available/np.maximum(out,1e-30))
        qx=np.where(qx>=0,qx*scale[:-1,:],qx*scale[1:,:])
        qy=np.where(qy>=0,qy*scale[:,:-1],qy*scale[:,1:])
        vol=np.zeros_like(self.depth)
        transx=qx*dt
        transy=qy*dt
        vol[:-1,:]-=transx;vol[1:,:]+=transx
        vol[:,:-1]-=transy;vol[:,1:]+=transy
        self.depth+=vol/(self.dx**2)
        # Numerical roundoff only; no routine clipping that invents or removes water.
        if np.min(self.depth)<-1e-9:raise FloatingPointError('negative water: flux limiter failed')
        self.depth=np.maximum(0.,self.depth)
        if return_flux:
            return dict(x=transx.copy(),y=transy.copy())
    def sphere_buoyancy(self,radius,center_height,water_level,density=1000.):
        """Hydrostatic force on immersed part of sphere; center_height global z."""
        h=np.clip(water_level-(center_height-radius),0,2*radius)
        displaced=np.pi*h*h*(radius-h/3.)
        return float(displaced*density*G)
