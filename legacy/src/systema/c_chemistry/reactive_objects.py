"""Conservative condensed/gas chemistry and approximate reactive solid shrinkage.

A reacting solid and a bounded nearby gas parcel form a CLOSED chemical system.
The chemistry is a validated stoichiometrically balanced *reduced mechanism*;
voxel shrinkage is a morphological proxy, NOT a front-resolved thermo-chemical
fracture/combustion field.  It never creates or destroys element inventories.
"""
from __future__ import annotations
from dataclasses import dataclass,field
import numpy as np
from systema.c_chemistry.chemistry import Mixture,Reactor,REACTIONS
from systema.m_matter.geometry import VoxelSolid

GASEOUS=frozenset(['O2','CO2','H2O','CH4','N2','H2'])

@dataclass
class ReactiveObject:
    condensed:Mixture
    gas:Mixture=field(default_factory=Mixture)
    energy_released_j:float=0.
    total_reaction_extent_mol:float=0.
    def total_mass(self):return self.condensed.mass_kg+self.gas.mass_kg
    def total_elements(self):
        result=self.condensed.elemental_moles()
        for k,v in self.gas.elemental_moles().items():result[k]=result.get(k,0.)+v
        return result
    def step(self,temp_k,dt,reactor=None):
        if dt<0:raise ValueError('negative reaction time')
        reactor=reactor or Reactor()
        previous=self.total_elements()
        mass_before=self.total_mass()
        mix=Mixture(dict(self.condensed.moles))
        mix.add(self.gas)
        events=reactor.step(mix,temp_k,dt)
        condensed={k:v for k,v in mix.moles.items() if k not in GASEOUS and v>0}
        gas={k:v for k,v in mix.moles.items() if k in GASEOUS and v>0}
        self.condensed=Mixture(condensed)
        self.gas=Mixture(gas)
        after=self.total_elements()
        if abs(self.total_mass()-mass_before)>2e-5*max(1.,mass_before):
            raise ArithmeticError('chemistry violated mass budget')
        if any(abs(previous.get(k,0.)-after.get(k,0.))>1e-8*max(1.,v) for k,v in previous.items()):
            raise ArithmeticError('chemistry violated element budget')
        energy=sum(e.energy_j for e in events)
        self.energy_released_j+=energy
        self.total_reaction_extent_mol+=sum(e.extent_mol for e in events)
        return events
    def adapt_solid_geometry(self,solid:VoxelSolid,previous_condensed_mass:float):
        """Remove outer voxels to represent condensed mass loss; keep exact mass in
        effective density while voxel shape is quantized. Never add matter.

        Since this is surface-based erosion, it is NOT a spatially resolved
        combustion front. If mass increases, only effective density changes.
        """
        after=self.condensed.mass_kg
        if previous_condensed_mass<=0:raise ValueError('invalid old solid mass')
        if solid.occupied==0:
            if after>0:raise ValueError('cannot add mass to empty voxel shape')
            return
        current=solid.occupied
        if after<=0:
            solid.edit(cells=np.zeros_like(solid.cells),effective_mass_kg=0.)
            return
        desired=min(current,max(1,int(np.ceil(current*after/previous_condensed_mass))))
        if desired<current:
            ijk=np.argwhere(solid.cells)
            # Remove cells most distant from COM first, deterministic tie-break.
            centered=ijk-ijk.mean(axis=0)
            radius2=np.sum(centered**2,axis=1)
            order=np.argsort(-radius2,kind='stable')
            remove=ijk[order[:current-desired]]
            cells=solid.cells.copy()
            cells[tuple(remove.T)]=False
            solid.edit(cells=cells,effective_mass_kg=after)
        elif solid.effective_mass_kg!=after:
            solid.edit(effective_mass_kg=after)
    def to_dict(self):
        return dict(condensed=dict(moles=dict(self.condensed.moles),energy_j=self.condensed.energy_j),
                    gas=dict(moles=dict(self.gas.moles),energy_j=self.gas.energy_j),
                    energy_released_j=self.energy_released_j,total_reaction_extent_mol=self.total_reaction_extent_mol)
    @classmethod
    def from_dict(cls,d):
        return cls(Mixture(moles=dict(d['condensed']['moles']),energy_j=d['condensed'].get('energy_j',0.)),
                   Mixture(moles=dict(d['gas']['moles']),energy_j=d['gas'].get('energy_j',0.)),
                   d.get('energy_released_j',0.),d.get('total_reaction_extent_mol',0.))
