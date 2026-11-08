"""Periodic 3D vacuum Maxwell solver with a symmetric leapfrog update.

This is an actual discretization of the source-free curl equations,
using a centered spatial difference on a periodic co-located grid and a
time-centered (velocity-Verlet) update. It is NOT a full Yee staggered-mesh
FDTD code and has no charged matter, conductors, PML, dispersion or dielectric
interfaces. The physical speed of light is NOT reduced for convenience.
"""
from __future__ import annotations
import math
import numpy as np

EPSILON_0=8.8541878128e-12
LIGHT_SPEED=299792458.
MU_0=1./(EPSILON_0*LIGHT_SPEED*LIGHT_SPEED)


class PeriodicMaxwell3D:
    def __init__(self,electric_v_m,magnetic_t,dx_m):
        self.E=np.asarray(electric_v_m,dtype=np.float64).copy()
        self.B=np.asarray(magnetic_t,dtype=np.float64).copy()
        self.dx=float(dx_m)
        if (self.E.shape!=self.B.shape or self.E.ndim!=4 or self.E.shape[0]!=3
            or min(self.E.shape[1:])<4 or int(np.prod(self.E.shape[1:]))>100_000
            or not np.isfinite(self.E).all() or not np.isfinite(self.B).all()
            or not math.isfinite(self.dx) or self.dx<=0):
            raise ValueError('invalid periodic 3D Maxwell field')
        self.elapsed_s=0.
        self.steps=0

    @classmethod
    def vacuum(cls,shape,dx_m):
        shape=tuple(shape)
        if len(shape)!=3 or any(isinstance(i,bool) or not isinstance(i,int)
                                or i<4 for i in shape):
            raise ValueError('Maxwell grid needs three integer axes >=4')
        return cls(np.zeros((3,*shape)),np.zeros((3,*shape)),dx_m)

    def _derivative(self,component,axis):
        return (np.roll(component,-1,axis=axis)
                -np.roll(component,1,axis=axis))/(2*self.dx)

    def curl(self,field):
        f=np.asarray(field,dtype=float)
        if f.shape!=self.E.shape:
            raise ValueError('curl shape mismatch')
        d=self._derivative
        return np.stack((d(f[2],1)-d(f[1],2),
                         d(f[0],2)-d(f[2],0),
                         d(f[1],0)-d(f[0],1)))

    def divergence(self,field):
        f=np.asarray(field,dtype=float)
        if f.shape!=self.E.shape:
            raise ValueError('divergence shape mismatch')
        return (self._derivative(f[0],0)+
                self._derivative(f[1],1)+self._derivative(f[2],2))

    @property
    def energy_j(self):
        return float(.5*self.dx**3*
                     np.sum(EPSILON_0*self.E**2+self.B**2/MU_0))

    @property
    def max_divergence_e(self):
        return float(np.max(np.abs(self.divergence(self.E))))

    @property
    def max_divergence_b(self):
        return float(np.max(np.abs(self.divergence(self.B))))

    def required_substeps(self,seconds,max_substeps=10000):
        dt=float(seconds)
        if not math.isfinite(dt) or dt<=0:
            raise ValueError('Maxwell integration time must be positive and finite')
        # Conservative CFL bound for the central-difference curl operator.
        limit=.8*self.dx/(math.sqrt(3.)*LIGHT_SPEED)
        count=int(math.ceil(dt/limit))
        if count>max_substeps:
            raise RuntimeError(f'Maxwell physical-c step needs {count} substeps; '
                               'choose a smaller local EM time window or coarser mesh')
        return count

    def step(self,seconds):
        n=self.required_substeps(seconds)
        dt=float(seconds)/n
        e=self.E.copy()
        b=self.B.copy()
        # The symmetric split preserves periodic discrete divergence constraints
        # to roundoff because divergence(curl(field)) = 0 on this grid.
        for _ in range(n):
            half_b=b-.5*dt*self.curl(e)
            next_e=e+dt*LIGHT_SPEED**2*self.curl(half_b)
            next_b=half_b-.5*dt*self.curl(next_e)
            if not np.isfinite(next_e).all() or not np.isfinite(next_b).all():
                raise FloatingPointError('nonfinite electromagnetic update')
            e,b=next_e,next_b
        self.E=e
        self.B=b
        self.elapsed_s+=float(seconds)
        self.steps+=1
        return n

    def to_dict(self):
        return dict(electric_v_m=self.E.tolist(),magnetic_t=self.B.tolist(),
                    dx_m=self.dx,elapsed_s=self.elapsed_s,steps=self.steps)

    @classmethod
    def from_dict(cls,data):
        x=cls(data['electric_v_m'],data['magnetic_t'],data['dx_m'])
        x.elapsed_s=float(data.get('elapsed_s',0.))
        x.steps=int(data.get('steps',0))
        if not math.isfinite(x.elapsed_s) or x.elapsed_s<0 or x.steps<0:
            raise ValueError('invalid Maxwell snapshot clock')
        return x
