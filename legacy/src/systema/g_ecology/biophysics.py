"""Reduced-order animal tissue trauma and metabolism linked to physical impact.
Represents generic tissue physics, not a clinically validated injury model.
Detailed organ biomechanics belong to System B.
"""
from __future__ import annotations
from dataclasses import dataclass
import math
from systema.units import G

@dataclass
class TissueRegion:
    mass_kg:float
    effective_area_m2:float
    damage:float=0.
    blood_loss_kg:float=0.
    temperature_k:float=310.
    yield_stress_pa:float=1.5e5
    toughness_j_m2:float=2000.
    def impact(self,impulse_ns:float,duration_s:float,contact_area_m2:float,transferred_energy_j:float):
        """Approximate stress from impulse/time/area, damage from dissipated work.
        No weapon damage tables; same law evaluates any interacting object.
        """
        if min(duration_s,contact_area_m2)<1e-9:raise ValueError('invalid impact duration or area')
        peak_stress=abs(impulse_ns)/(duration_s*contact_area_m2)
        energetic=max(0.,transferred_energy_j)/(max(self.toughness_j_m2*self.effective_area_m2,1e-9))
        overload=max(0.,peak_stress/self.yield_stress_pa-1.)
        increment=min(1.,energetic*min(1.,overload))
        self.damage=min(1.,self.damage+increment)
        self.blood_loss_kg+=max(0.,increment)*.002*self.mass_kg
        return dict(stress_pa=peak_stress,damage_increment=increment,blood_loss_kg=self.blood_loss_kg)

@dataclass
class Organism:
    name:str
    body_mass_kg:float
    stored_energy_j:float
    temperature_k:float=310.
    blood_kg:float=4.
    disease_load:float=0.
    tissues:dict[str,TissueRegion]|None=None
    def __post_init__(self):
        if self.tissues is None:self.tissues={'torso':TissueRegion(self.body_mass_kg*.45,.6)}
    def metabolism(self,dt_s,ambient_k,work_j=0.,food_energy_j=0.):
        """Net energy and simple thermal loss; neither glucose nor oxygen cells modeled."""
        if dt_s<0:raise ValueError('negative dt')
        basal_w=3.4*self.body_mass_kg**.75 # approximate mammal allometry
        cost=(basal_w+max(0.,work_j)/max(dt_s,1e-12))*dt_s
        self.stored_energy_j=max(0.,self.stored_energy_j-cost+food_energy_j)
        self.temperature_k+=(.002*(ambient_k-self.temperature_k))*dt_s/3600
        return cost
    @property
    def physically_viable(self):
        return self.blood_kg>0 and self.stored_energy_j>0 and all(t.damage<.999 for t in self.tissues.values())
