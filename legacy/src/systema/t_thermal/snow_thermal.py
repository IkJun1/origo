"""Finite, spatially local, body-to-snow fusion thermal contact contract."""
from __future__ import annotations
from dataclasses import dataclass
import math

FUSION_K=273.15
MELT_J_PER_M3=334000.*1000.

@dataclass(frozen=True)
class SnowThermalLink:
    body_id:str
    cell:tuple[int,int]
    conductance_w_k:float
    reach_m:float

    def __post_init__(self):
        if not isinstance(self.body_id,str) or not self.body_id:
            raise ValueError('invalid snow source body identity')
        try:cell=tuple(self.cell)
        except TypeError as exc:raise ValueError('invalid snow thermal cell') from exc
        if len(cell)!=2 or any(type(x) is not int or x<0 for x in cell):
            raise ValueError('snow thermal cell needs nonnegative indices')
        object.__setattr__(self,'cell',cell)
        for field in ('conductance_w_k','reach_m'):
            value=float(getattr(self,field))
            if not math.isfinite(value) or value<0 or (
                field=='conductance_w_k' and value<=0):
                raise ValueError('invalid finite snow heat link parameter')
            object.__setattr__(self,field,value)

    def to_dict(self):
        return dict(body_id=self.body_id,cell=list(self.cell),
                    conductance_w_k=self.conductance_w_k,reach_m=self.reach_m)

    @classmethod
    def from_dict(cls,data):
        return cls(**data)
