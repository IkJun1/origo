"""Closed finite-atmosphere rainfall and surface evaporation.

Only the explicitly owned surface water / soil / atmospheric-water volume is
transferred. Forcing rates are prescribed, not a meteorological PDE. Latent
heat must be accounted for by a separate calibrated energy boundary model.
"""
from __future__ import annotations
from dataclasses import dataclass
import math
import numpy as np


def _nonnegative(x, label):
    try:
        x=float(x)
    except (TypeError,ValueError) as error:
        raise ValueError(f'invalid {label}') from error
    if not math.isfinite(x) or x<0:
        raise ValueError(f'invalid {label}')
    return x


@dataclass
class HydrologicCycle:
    rainfall_rate_m_s: float=0.
    evaporation_rate_m_s: float=0.
    total_rain_m3: float=0.
    total_evaporation_m3: float=0.

    def __post_init__(self):
        for key in ('rainfall_rate_m_s','evaporation_rate_m_s',
                    'total_rain_m3','total_evaporation_m3'):
            setattr(self,key,_nonnegative(getattr(self,key),key))

    def exchange(self, surface, soil, dt_s, *, snowpack=None, ambient_k=None):
        """Redistribute water without inventing precipitation or evaporation.

        The atmospheric reservoir is finite. Rainfall is uniform across the
        local basin (a simplified climate forcing). Evaporation is bounded
        per cell by available surface water, credited back to atmosphere.
        """
        dt=_nonnegative(dt_s,'water cycle time')
        soil._check_surface(surface)
        if dt==0:
            return dict(rain_m3=0.,evaporation_m3=0.)
        cells=surface.depth.size
        area=surface.dx**2
        requested=self.rainfall_rate_m_s*area*cells*dt
        if not math.isfinite(requested):
            raise ValueError('rain forcing overflow')
        rain=min(requested,soil.atmospheric_water_m3)
        snowfall=0.
        melted=0.
        snow_stage=None
        if snowpack is not None:
            if (snowpack.swe_m3.shape!=surface.depth.shape
                or not math.isclose(snowpack.dx,surface.dx,rel_tol=1e-12)):
                raise ValueError('snowpack and surface water grids are incompatible')
            snow_stage,liquid_m3,snowfall,melted=snowpack.preview(
                rain,ambient_k,dt)
            additional_water=liquid_m3/area
        else:
            additional_water=rain/cells/area
        evap_req=self.evaporation_rate_m_s*dt
        # Evaluate the entire transaction from staged copies.
        staged_surface=surface.depth+additional_water
        evaporated=np.minimum(staged_surface,evap_req)*area
        total_evap=float(evaporated.sum())
        new_depth=staged_surface-evaporated/area
        new_atm=soil.atmospheric_water_m3-rain+total_evap
        if (not np.isfinite(new_depth).all() or np.min(new_depth)<-1e-12
            or not math.isfinite(new_atm) or new_atm< -1e-12):
            raise FloatingPointError('nonfinite water cycle transaction')
        surface.depth=new_depth
        soil.atmospheric_water_m3=new_atm
        if snowpack is not None:
            snowpack.swe_m3=snow_stage
            snowpack.total_snowfall_m3+=snowfall
            snowpack.total_melt_m3+=melted
        self.total_rain_m3+=rain
        self.total_evaporation_m3+=total_evap
        return dict(rain_m3=rain,evaporation_m3=total_evap,
                    snowfall_m3=snowfall,melt_m3=melted)

    def to_dict(self):
        return dict(rainfall_rate_m_s=self.rainfall_rate_m_s,
                    evaporation_rate_m_s=self.evaporation_rate_m_s,
                    total_rain_m3=self.total_rain_m3,
                    total_evaporation_m3=self.total_evaporation_m3)

    @classmethod
    def from_dict(cls, data):
        return cls(**data)
