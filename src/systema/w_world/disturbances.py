"""Deterministic, time-stamped regional disturbance propagation.

A reduced-order causal *planning* model for fire/flood/airborne material fronts.
It creates scheduled regional events independently of observation/visit order.
It does not numerically solve wildfire flame fronts, groundwater PDEs or weather.

All planning is done from a declared source/time/speed/attenuation; there is no
retroactive invention of a past event when an observer first visits a region.
"""
from __future__ import annotations
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class Disturbance:
    source_x:int
    source_y:int
    start_day:int
    kind:str
    speed_m_per_day:float
    max_radius_m:float
    intensity:float=1.
    attenuation_m:float=1000.
    def __post_init__(self):
        if self.kind not in ('fire','rain','flood','pathogen'):
            raise ValueError('unsupported disturbance type')
        if min(self.speed_m_per_day,self.attenuation_m)<=0 or self.max_radius_m<0 or self.intensity<0:
            raise ValueError('invalid disturbance parameters')
        if self.start_day<0:raise ValueError('negative start day')


def radial_events(p:Disturbance,region_size=128.,world_chunks=64):
    """Schedule bounded event arrivals using straight-line propagation speed.

    First event is at source day.  Later arrivals ceil(distance / speed),
    intensity decays exp(-distance / attenuation).  Same event list for every
    sequence of chunk visits; does NOT rely on the mutable local region state.
    """
    if not (0<=p.source_x<world_chunks and 0<=p.source_y<world_chunks):
        raise ValueError('source outside world')
    if region_size<=0:raise ValueError('invalid chunk size')
    span=int(math.ceil(p.max_radius_m/region_size))
    entries=[]
    for x in range(max(0,p.source_x-span),min(world_chunks,p.source_x+span+1)):
        for y in range(max(0,p.source_y-span),min(world_chunks,p.source_y+span+1)):
            dist=region_size*math.hypot(x-p.source_x,y-p.source_y)
            if dist>p.max_radius_m+1e-10:continue
            arrival=p.start_day+math.ceil(dist/p.speed_m_per_day)
            strength=p.intensity*math.exp(-dist/p.attenuation_m)
            entries.append(dict(x=x,y=y,day=arrival,kind=p.kind,
                                intensity=strength,source=[p.source_x,p.source_y],
                                distance_m=round(dist,8),model='radial_reduced_order_v1'))
    return sorted(entries,key=lambda e:(e['day'],e['x'],e['y']))
