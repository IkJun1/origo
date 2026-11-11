"""Physically conditioned, calibrated-in-future material transformations.
No magic object recipe; progress depends on temperature and elapsed time.
Aggregated clay ceramic firing is not a full mineral phase model.
"""
from __future__ import annotations
from dataclasses import dataclass
import math

@dataclass
class ClayFiring:
    free_water_fraction:float=.12
    chemically_bound_water_fraction:float=.06
    ceramic_progress:float=0.
    def advance(self,temperature_k,dt_s,air_humidity=.5):
        if dt_s<0:raise ValueError('negative time')
        if temperature_k>310:
            drying_rate=.0004*math.exp(min(10.,(temperature_k-350)/90.))*max(.1,1-air_humidity)
            self.free_water_fraction*=math.exp(-drying_rate*dt_s)
        if temperature_k>670:
            dehydroxylation_rate=.00002*math.exp(min(10.,(temperature_k-750)/120.))
            self.chemically_bound_water_fraction*=math.exp(-dehydroxylation_rate*dt_s)
        if temperature_k>1020 and self.free_water_fraction<.02:
            sinter_rate=.00012*math.exp(min(8.,(temperature_k-1100)/120.))
            self.ceramic_progress=1-(1-self.ceramic_progress)*math.exp(-sinter_rate*dt_s)
    @property
    def effective_material(self):return 'ceramic' if self.ceramic_progress>.95 else 'clay'
