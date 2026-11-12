"""Finite snow-water-equivalent inventory over a shared local terrain grid.

Precipitation is debited from the existing finite atmospheric water store.
Freezing precipitation is stored as ice/snow, warming melts snow to the same
surface-water grid. The seasonal melt law is a prescribed degree-day proxy,
NOT a coupled sensible/latent enthalpy or crystal microphysics solver.
"""
from __future__ import annotations

import math
import numpy as np


class Snowpack2D:
    def __init__(self,snow_water_equivalent_m3,origin_xy,dx_m, *,
                 snow_density_kg_m3=300.,melt_rate_m_s_k=2e-7,
                 total_snowfall_m3=0.,total_melt_m3=0.,linked_thermal_melt_j=0.):
        self.swe_m3=np.asarray(snow_water_equivalent_m3,dtype=float).copy()
        self.origin_xy=np.asarray(origin_xy,dtype=float).copy()
        self.dx=float(dx_m)
        self.snow_density=float(snow_density_kg_m3)
        self.melt_rate=float(melt_rate_m_s_k)
        self.total_snowfall_m3=float(total_snowfall_m3)
        self.total_melt_m3=float(total_melt_m3)
        self.linked_thermal_melt_j=float(linked_thermal_melt_j)
        if (self.swe_m3.ndim!=2 or min(self.swe_m3.shape)<2
            or self.swe_m3.size>1_000_000
            or not np.isfinite(self.swe_m3).all() or (self.swe_m3<0).any()
            or self.origin_xy.shape!=(2,) or not np.isfinite(self.origin_xy).all()
            or not math.isfinite(self.dx) or self.dx<=0
            or not math.isfinite(self.snow_density) or not 50<=self.snow_density<=917
            or not math.isfinite(self.melt_rate) or self.melt_rate<0
            or not math.isfinite(self.total_snowfall_m3) or self.total_snowfall_m3<0
            or not math.isfinite(self.total_melt_m3) or self.total_melt_m3<0
            or not math.isfinite(self.linked_thermal_melt_j) or self.linked_thermal_melt_j<0):
            raise ValueError('invalid finite snowpack')

    @classmethod
    def uniform(cls,shape,origin_xy,dx_m,initial_swe_depth_m=0.,**kwargs):
        shape=tuple(shape)
        value=float(initial_swe_depth_m);dx=float(dx_m)
        if (len(shape)!=2 or any(type(v)!=int or v<2 for v in shape)
            or shape[0]*shape[1]>1_000_000
            or not math.isfinite(value) or value<0
            or not math.isfinite(dx) or dx<=0):
            raise ValueError('invalid snowpack extent and initial water equivalent')
        return cls(np.full(shape,value*dx*dx),origin_xy,dx,**kwargs)

    @property
    def total_water_m3(self):
        return float(self.swe_m3.sum())

    @property
    def snow_mass_kg(self):
        # Water-equivalent volume includes the same physical water molecules.
        return 1000.*self.total_water_m3

    def _corner(self,ix,iy,field):
        nx,ny=field.shape
        valid=(ix>=0)&(ix<nx)&(iy>=0)&(iy<ny)
        return np.where(valid,field[np.clip(ix,0,nx-1),np.clip(iy,0,ny-1)],0.)

    def displacement_gradient(self,x_m,y_m):
        xx,yy=np.broadcast_arrays(np.asarray(x_m,dtype=float),
                                   np.asarray(y_m,dtype=float))
        if xx.size>1_000_000 or not np.isfinite(xx).all() or not np.isfinite(yy).all():
            raise ValueError('invalid snow height coordinates')
        gx=(xx-self.origin_xy[0])/self.dx-.5
        gy=(yy-self.origin_xy[1])/self.dx-.5
        ix=np.floor(gx).astype(np.int64);iy=np.floor(gy).astype(np.int64)
        tx=gx-ix;ty=gy-iy
        sx=tx*tx*(3-2*tx);sy=ty*ty*(3-2*ty)
        dsx=6*tx*(1-tx)/self.dx;dsy=6*ty*(1-ty)/self.dx
        heights=self.swe_m3*1000./(self.snow_density*self.dx**2)
        a=self._corner(ix,iy,heights)
        b=self._corner(ix+1,iy,heights)
        c=self._corner(ix,iy+1,heights)
        d=self._corner(ix+1,iy+1,heights)
        lo=a+(b-a)*sx
        hi=c+(d-c)*sx
        return (lo+(hi-lo)*sy,
                ((b-a)*(1-sy)+(d-c)*sy)*dsx,
                (hi-lo)*dsy)

    def height_many(self,x_m,y_m):
        return self.displacement_gradient(x_m,y_m)[0]

    def preview(self,rain_m3,ambient_k,dt_s):
        """Return a proposed pair of snow and liquid water volumes per cell."""
        rain=float(rain_m3);temp=float(ambient_k);dt=float(dt_s)
        if (not math.isfinite(rain) or rain<0 or
            not math.isfinite(temp) or temp<=0 or
            not math.isfinite(dt) or dt<0):
            raise ValueError('invalid snowfall/melting boundary conditions')
        count=self.swe_m3.size
        snowfall=rain if temp<273.15 else 0.
        rain_liquid=rain-snowfall
        staged=self.swe_m3+snowfall/count
        melt_cap=max(0.,temp-273.15)*self.melt_rate*dt*self.dx**2
        melted=np.minimum(staged,melt_cap)
        new_snow=staged-melted
        liquid=melted+rain_liquid/count
        if not np.isfinite(new_snow).all() or not np.isfinite(liquid).all():
            raise FloatingPointError('nonfinite snow-water phase transfer')
        return new_snow,liquid,snowfall,float(melted.sum())

    def to_dict(self):
        return dict(snow_water_equivalent_m3=self.swe_m3.tolist(),
                    origin_xy=self.origin_xy.tolist(),dx_m=self.dx,
                    snow_density_kg_m3=self.snow_density,
                    melt_rate_m_s_k=self.melt_rate,
                    total_snowfall_m3=self.total_snowfall_m3,
                    total_melt_m3=self.total_melt_m3,
                    linked_thermal_melt_j=self.linked_thermal_melt_j)

    @classmethod
    def from_dict(cls,record):
        return cls(**record)
