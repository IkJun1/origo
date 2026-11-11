"""Spatially bounded feeding link between a named plant and animal proxy.

The link never invents food. A physically proximate, registered animal
takes a limited mass of carbon from an explicitly owned individual plant.
The receiving metabolic reserve is an energy approximation; bulk mass and
complete oxygen/CO2 stoichiometry remain outside this linked reference.
"""
from __future__ import annotations
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class GrazingLink:
    animal_id: str
    plant_id: str
    carbon_rate_kg_s: float
    reach_m: float

    def __post_init__(self):
        if not isinstance(self.animal_id,str) or not self.animal_id:
            raise ValueError('invalid grazing animal id')
        if not isinstance(self.plant_id,str) or not self.plant_id:
            raise ValueError('invalid grazing plant id')
        for name in ('carbon_rate_kg_s','reach_m'):
            value=float(getattr(self,name))
            if not math.isfinite(value) or value<=0:
                raise ValueError('invalid grazing '+name)

    def to_dict(self):
        return dict(animal_id=self.animal_id,plant_id=self.plant_id,
                    carbon_rate_kg_s=self.carbon_rate_kg_s,reach_m=self.reach_m)

    @classmethod
    def from_dict(cls,data):
        return cls(**data)
