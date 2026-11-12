"""Explicit finite-domain bridge from source events to wave pressure pulses.

This is an *impulsive source proxy*. The legacy Sound event represents a
finite-duration sinusoid measured in Pa*m at 1 m, whereas depositing a
pressure increment into one grid cell does not model a physical monopole
source or a calibrated acoustic volume velocity. No energy equality is
asserted between both representations.
"""
from __future__ import annotations
from dataclasses import dataclass
import math
import numpy as np


@dataclass
class AcousticSourceLink:
    field_id: str
    origin_m: tuple[float,float,float]
    gain_pa_per_pa_m: float=1.
    event_cursor: int=0
    source_energy_j: float=0.
    deposited_events: int=0

    def __post_init__(self):
        if not isinstance(self.field_id,str) or not self.field_id:
            raise ValueError('invalid acoustic wave field ID')
        try:self.origin_m=tuple(map(float,self.origin_m))
        except (TypeError, ValueError) as e:raise ValueError('invalid acoustic origin') from e
        if len(self.origin_m)!=3 or not all(map(math.isfinite,self.origin_m)):
            raise ValueError('acoustic origin must be finite XYZ')
        self.gain_pa_per_pa_m=float(self.gain_pa_per_pa_m)
        if not math.isfinite(self.gain_pa_per_pa_m) or self.gain_pa_per_pa_m<0:
            raise ValueError('acoustic source gain must be finite nonnegative')
        if isinstance(self.event_cursor,bool) or not isinstance(self.event_cursor,int) or self.event_cursor<0:
            raise ValueError('invalid source event cursor')
        self.source_energy_j=float(self.source_energy_j)
        if not math.isfinite(self.source_energy_j):
            raise ValueError('invalid acoustic source energy journal')
        if isinstance(self.deposited_events,bool) or not isinstance(self.deposited_events,int) or self.deposited_events<0:
            raise ValueError('invalid acoustic source count')

    def cell_for(self, source, field):
        point=np.asarray(source,dtype=float)
        if point.shape!=(3,) or not np.all(np.isfinite(point)):
            raise ValueError('invalid world acoustic source')
        cell=np.floor((point-np.asarray(self.origin_m))/field.dx).astype(int)
        if any(v<0 or v>=extent for v,extent in zip(cell,field.p.shape)):
            return None  # sources outside this finite subdomain are not injected
        return tuple(map(int,cell))

    def to_dict(self):
        return dict(field_id=self.field_id,origin_m=list(self.origin_m),
                    gain_pa_per_pa_m=self.gain_pa_per_pa_m,
                    event_cursor=self.event_cursor,source_energy_j=self.source_energy_j,
                    deposited_events=self.deposited_events)

    @classmethod
    def from_dict(cls,data):
        return cls(**data)
