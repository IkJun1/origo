"""One deterministic region/day weather boundary for local multi-domain grids.

The coarse climate state is an EXTERNAL FORCING observation; it does not
inject water, carbon, or energy except through the already finite climate-
cycle reservoirs. Same World seed/region/day always yields the same forcing.
"""
from __future__ import annotations
from dataclasses import dataclass
import math
from systema.w_world.world import Region, DAY, WORLD_CHUNKS


@dataclass(frozen=True)
class RegionalClimateBoundary:
    region_x: int
    region_y: int
    rainfall_scale: float=1.
    insolation_scale: float=1.
    temperature_offset_k: float=0.

    def __post_init__(self):
        if any(type(k) is not int or k<0 or k>=WORLD_CHUNKS
               for k in (self.region_x,self.region_y)):
            raise ValueError('climate region coordinate outside World')
        for name in ('rainfall_scale','insolation_scale','temperature_offset_k'):
            v=float(getattr(self,name))
            if not math.isfinite(v):
                raise ValueError('climate boundary parameters must be finite')
            if name in ('rainfall_scale','insolation_scale') and not 0<=v<=4:
                raise ValueError('climate forcing scales outside safe range')

    def sample(self,seed,world_time_s):
        t=float(world_time_s)
        if not math.isfinite(t) or t<0:
            raise ValueError('climate boundary needs a finite nonnegative world time')
        day=int(math.floor(t/DAY))
        temp_k,precipitation_m_day,insolation=Region(
            self.region_x,self.region_y,int(seed)).weather(day)
        new_temp=temp_k+self.temperature_offset_k
        if not new_temp>0:
            raise ValueError('climate forcing temperature would be nonphysical')
        return dict(day=day,ambient_k=new_temp,
                    rain_m_s=precipitation_m_day*self.rainfall_scale/DAY,
                    insolation=insolation*self.insolation_scale)

    def to_dict(self):
        return dict(region_x=self.region_x,region_y=self.region_y,
                    rainfall_scale=self.rainfall_scale,
                    insolation_scale=self.insolation_scale,
                    temperature_offset_k=self.temperature_offset_k)

    @classmethod
    def from_dict(cls,record):
        return cls(**record)
