"""Finite-volume 3D linear acoustic pressure/air-velocity wave solver.

Pressure at cell centers, velocity at face centers, zero-normal velocity on
reflecting exterior boundaries. Explicit symmetric splitting in time.
Units: p [Pa], u [m/s], rho [kg/m3], K [Pa], dx [m], t [s].
"""
from __future__ import annotations
import math
import numpy as np


class AcousticWaveField3D:
    def __init__(self,pressure_pa,dx_m,*,density_kg_m3=1.2,
                 sound_speed_m_s=343.,velocity_x=None,velocity_y=None,
                 velocity_z=None,elapsed_s=0.,steps=0):
        p=np.asarray(pressure_pa,dtype=float)
        dx=float(dx_m);rho=float(density_kg_m3);c=float(sound_speed_m_s)
        if (p.ndim!=3 or min(p.shape)<4 or int(np.prod(p.shape))>100_000
            or not np.isfinite(p).all() or not math.isfinite(dx) or dx<=0
            or not math.isfinite(rho) or rho<=0 or not math.isfinite(c) or c<=0):
            raise ValueError('invalid acoustic wavefield')
        self.p=p.copy()
        self.dx=dx
        self.density=rho
        self.speed=c
        self.bulk_modulus=rho*c*c
        nx,ny,nz=p.shape
        self.ux=np.zeros((nx+1,ny,nz)) if velocity_x is None else np.asarray(velocity_x,dtype=float).copy()
        self.uy=np.zeros((nx,ny+1,nz)) if velocity_y is None else np.asarray(velocity_y,dtype=float).copy()
        self.uz=np.zeros((nx,ny,nz+1)) if velocity_z is None else np.asarray(velocity_z,dtype=float).copy()
        if (self.ux.shape!=(nx+1,ny,nz) or self.uy.shape!=(nx,ny+1,nz)
            or self.uz.shape!=(nx,ny,nz+1)
            or not np.isfinite(self.ux).all() or not np.isfinite(self.uy).all()
            or not np.isfinite(self.uz).all()
            or np.any(self.ux[[0,-1]]) or np.any(self.uy[:,[0,-1]])
            or np.any(self.uz[:,:,[0,-1]])):
            raise ValueError('acoustic face velocity violates reflective boundary')
        self.elapsed_s=float(elapsed_s)
        self.steps=int(steps)
        if not math.isfinite(self.elapsed_s) or self.elapsed_s<0 or self.steps<0:
            raise ValueError('invalid acoustic clock')

    @classmethod
    def still(cls,shape,dx_m,**kwargs):
        shape=tuple(shape)
        if len(shape)!=3 or any(not isinstance(k,int) or isinstance(k,bool)
                                or k<4 for k in shape):
            raise ValueError('invalid acoustic grid')
        return cls(np.zeros(shape),dx_m,**kwargs)

    @property
    def energy_j(self):
        pressure_energy=np.sum(self.p*self.p)/(2*self.bulk_modulus)
        motion_energy=.5*self.density*(np.sum(self.ux**2)+
                                      np.sum(self.uy**2)+np.sum(self.uz**2))
        return float((pressure_energy+motion_energy)*self.dx**3)

    def add_pressure_pulse(self,cell,amplitude_pa):
        if (len(cell)!=3 or any(not isinstance(v,(int,np.integer))
            or isinstance(v,(bool,np.bool_)) or v<0 or v>=size
            for v,size in zip(cell,self.p.shape))):
            raise ValueError('acoustic source cell outside grid')
        amplitude=float(amplitude_pa)
        if not math.isfinite(amplitude):
            raise ValueError('nonfinite acoustic source amplitude')
        if not math.isfinite(float(self.p[tuple(cell)]+amplitude)):
            raise FloatingPointError('acoustic source would overflow')
        self.p[tuple(cell)]+=amplitude

    def required_substeps(self,seconds, max_substeps=10000):
        dt=float(seconds)
        if not math.isfinite(dt) or dt<=0:
            raise ValueError('acoustic timestep must be positive')
        # Conservative 3D sound-speed CFL, face-staggered velocity.
        limit=.8*self.dx/(math.sqrt(3.)*self.speed)
        n=int(math.ceil(dt/limit))
        if n>max_substeps:
            raise RuntimeError(f'acoustic wave solver needs {n} substeps')
        return n

    def step(self,seconds):
        n=self.required_substeps(seconds)
        h=float(seconds)/n
        p=self.p.copy();ux=self.ux.copy();uy=self.uy.copy();uz=self.uz.copy()
        alpha=.5*h/(self.density*self.dx)
        beta=self.bulk_modulus*h/self.dx
        for _ in range(n):
            ux[1:-1]-=alpha*(p[1:]-p[:-1])
            uy[:,1:-1]-=alpha*(p[:,1:]-p[:,:-1])
            uz[:,:,1:-1]-=alpha*(p[:,:,1:]-p[:,:,:-1])
            p-=beta*(ux[1:]-ux[:-1]+uy[:,1:]-uy[:,:-1]+uz[:,:,1:]-uz[:,:,:-1])
            ux[1:-1]-=alpha*(p[1:]-p[:-1])
            uy[:,1:-1]-=alpha*(p[:,1:]-p[:,:-1])
            uz[:,:,1:-1]-=alpha*(p[:,:,1:]-p[:,:,:-1])
            if not (np.isfinite(p).all() and np.isfinite(ux).all()
                    and np.isfinite(uy).all() and np.isfinite(uz).all()):
                raise FloatingPointError('acoustic wave update diverged')
        self.p=p;self.ux=ux;self.uy=uy;self.uz=uz
        self.elapsed_s+=float(seconds)
        self.steps+=1
        return n

    def to_dict(self):
        return dict(pressure_pa=self.p.tolist(),dx_m=self.dx,
                    density_kg_m3=self.density,sound_speed_m_s=self.speed,
                    velocity_x=self.ux.tolist(),velocity_y=self.uy.tolist(),
                    velocity_z=self.uz.tolist(),elapsed_s=self.elapsed_s,
                    steps=self.steps)

    @classmethod
    def from_dict(cls,data):
        return cls(**data)
