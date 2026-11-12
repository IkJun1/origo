"""Opt-in rooted collision geometry for a finite individual plant carbon owner.

PlantPopulation is the biomass carbon owner. The fixed voxel Body provides
collision and visible geometry for that SAME individual inventory; its mass
is not an additional independent biological mass reservoir. Geometry is a
single simplified vertical stem, not anatomical branching or soft vegetation.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import numpy as np
from systema.m_matter.geometry import VoxelSolid
from systema.m_matter.materials import get_material

DRY_BIOMASS_CARBON_FRACTION=.45


@dataclass(frozen=True)
class PlantColliderLink:
    plant_id: str
    body_id: str
    pitch_m: float=.1
    max_voxels: int=512

    def __post_init__(self):
        if not self.plant_id or not isinstance(self.plant_id,str):
            raise ValueError('invalid collider plant ID')
        if not self.body_id or not isinstance(self.body_id,str):
            raise ValueError('invalid collider body ID')
        if not math.isfinite(float(self.pitch_m)) or not 0<float(self.pitch_m)<=.5:
            raise ValueError('invalid plant collision pitch')
        if (isinstance(self.max_voxels,bool) or not isinstance(self.max_voxels,int)
            or not 1<=self.max_voxels<=4096):
            raise ValueError('invalid maximum plant collision geometry')

    def to_dict(self):
        return dict(plant_id=self.plant_id,body_id=self.body_id,
                    pitch_m=float(self.pitch_m),max_voxels=self.max_voxels)

    @classmethod
    def from_dict(cls,record):
        return cls(**record)


def build_plant_solid(plant,link):
    """Exact dry mass is a property of carbon; stem cell count is quantized."""
    carbon=float(plant.carbon_kg)
    if not math.isfinite(carbon) or carbon<=0:
        raise ValueError('a visible plant needs positive finite carbon')
    dry_mass=carbon/DRY_BIOMASS_CARBON_FRACTION
    material='wood' if plant.species in ('tree','shrub') else 'straw'
    raw_mass_per_cell=get_material(material).density*link.pitch_m**3
    count=max(1,int(math.ceil(dry_mass/raw_mass_per_cell)))
    if count>link.max_voxels:
        raise RuntimeError(f'plant would require {count} stem voxels; '
                           'use a coarser plant model or larger pitch')
    shape=np.ones((1,1,count),dtype=bool)
    origin=np.array((-link.pitch_m*.5,-link.pitch_m*.5,0.))
    return VoxelSolid(shape,link.pitch_m,origin,material,
                      effective_mass_kg=dry_mass)
