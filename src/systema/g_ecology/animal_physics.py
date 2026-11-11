"""Force-controlled, rule-based 3D animal-body proxy and reduced metabolism.

A center-of-mass sphere proxy is rigid and collides with world geometry.
This is NOT anatomical articulation, neural control, muscle physiology,
species-calibrated locomotion, or System B/C human cognition.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
import math
import numpy as np
from systema.g_ecology.biophysics import Organism, TissueRegion

DIET_ENERGY_J_PER_KG_C = 3e7  # reduced food-energy equivalent, not calorimetric validation

# Reference-only adult masses and proxy radii; users may parameterize later.
SPECIES_BODY = {
    'deer': (110., .42, 3.),
    'horse': (450., .65, 2.5),
    'wolf': (40., .30, 3.4),
    'boar': (95., .35, 2.2),
    'rabbit': (2.5, .14, 2.5),
    'bird': (1.2, .12, 3.),
    'fish': (5., .18, 1.),
    'bear': (250., .55, 2.0),
}


def _valid_point(point):
    try:
        p=np.asarray(point,dtype=float)
    except (TypeError, ValueError) as exc:
        raise ValueError('invalid animal target') from exc
    if p.shape!=(2,) or not np.isfinite(p).all():
        raise ValueError('animal target must be finite XY')
    return tuple(map(float,p))


@dataclass
class PhysicalAnimalState:
    animal_id: str
    body_id: str
    organism: Organism
    max_speed_m_s: float
    max_force_n: float
    initial_energy_j: float
    goal_xy: tuple[float,float]|None=None
    last_force_xy: tuple[float,float]=(0.,0.)
    total_traction_work_j: float=0.
    dietary_energy_j: float=0.

    def __post_init__(self):
        if not isinstance(self.animal_id,str) or not self.animal_id:
            raise ValueError('invalid animal id')
        if not isinstance(self.body_id,str) or not self.body_id:
            raise ValueError('invalid animal body id')
        for name in ('max_speed_m_s','max_force_n','initial_energy_j','total_traction_work_j','dietary_energy_j'):
            value=float(getattr(self,name))
            if not math.isfinite(value) or value<0 or (name in ('max_speed_m_s','max_force_n','initial_energy_j') and value<=0):
                raise ValueError('invalid physical animal parameter: '+name)
            setattr(self,name,value)
        if self.goal_xy is not None:self.goal_xy=_valid_point(self.goal_xy)
        self.last_force_xy=_valid_point(self.last_force_xy)

    def set_goal(self,target_xy):
        self.goal_xy=None if target_xy is None else _valid_point(target_xy)

    def apply_traction(self,world,dt):
        """Controller writes ONLY forces, never directly changes position."""
        b=world.mechanics.bodies[self.body_id]
        a=world.animals[self.animal_id]
        self.last_force_xy=(0.,0.)
        a.action='rest'
        if self.goal_xy is None or not self.organism.physically_viable:
            return
        # A ground reaction is a prerequisite; airborne "walking" must not
        # produce a thruster. Reduced-order traction has no articulated gait.
        ground=world.surface_at(float(b.position[0]),float(b.position[1])).height_m
        if b.position[2]-b.radius>ground+.08:
            a.action='airborne'
            return
        direction=np.asarray(self.goal_xy)-b.position[:2]
        length=float(np.linalg.norm(direction))
        if length<.12:
            return
        preferred_speed=min(self.max_speed_m_s,length/max(float(dt),1e-9))
        desired_velocity=(direction/length)*preferred_speed
        requested=b.mass*2.*(desired_velocity-b.velocity[:2])
        norm=float(np.linalg.norm(requested))
        if norm>self.max_force_n:
            requested*=self.max_force_n/norm
        b.force[:2]+=requested
        self.last_force_xy=tuple(map(float,requested))
        a.action='seek'

    def after_mechanics(self,world,dt,ambient_k,contacts):
        b=world.mechanics.bodies[self.body_id]
        a=world.animals[self.animal_id]
        # Actual new position is accepted only from the mechanics integrator.
        a.position=b.position.copy()
        traction=np.asarray(self.last_force_xy)
        power=max(0.,float(np.dot(traction,b.velocity[:2])))
        work=power*dt
        self.total_traction_work_j+=work
        before_energy=self.organism.stored_energy_j
        self.organism.metabolism(dt,ambient_k,work_j=work)
        spent=max(0.,before_energy-self.organism.stored_energy_j)
        dietary_spent=min(self.dietary_energy_j,spent)
        self.dietary_energy_j-=dietary_spent
        a.energy=float(np.clip(self.organism.stored_energy_j/self.initial_energy_j,0.,1.))
        a.fatigue=float(np.clip(a.fatigue+work/max(self.initial_energy_j,1.)*.05
                                -(.00005*dt if a.action=='rest' else 0.),0.,1.))
        for c in contacts:
            if c.a!=b.id and c.b!=b.id:
                continue
            if c.impulse<=0 or abs(c.relative_speed)<1.:
                continue
            tissue=self.organism.tissues['torso']
            prior=tissue.blood_loss_kg
            kinetic=.5*b.mass*max(0.,abs(c.relative_speed))**2
            tissue.impact(c.impulse,max(dt,1e-6),
                          max(.002,math.pi*(b.radius*.35)**2),kinetic)
            self.organism.blood_kg=max(0.,self.organism.blood_kg-
                                      (tissue.blood_loss_kg-prior))
        damage=max((t.damage for t in self.organism.tissues.values()),default=0.)
        a.health=float(np.clip(min(a.health,1.-damage),0.,1.))
        if not self.organism.physically_viable:
            a.action='immobile'
        b.temperature=self.organism.temperature_k
        return dietary_spent/DIET_ENERGY_J_PER_KG_C

    def feed_from_plant_carbon(self,carbon_kg):
        if not math.isfinite(float(carbon_kg)) or carbon_kg<0:
            raise ValueError('invalid diet carbon transfer')
        energy=float(carbon_kg)*DIET_ENERGY_J_PER_KG_C
        self.organism.stored_energy_j+=energy
        self.dietary_energy_j+=energy
        return energy

    def to_dict(self):
        record=asdict(self)
        return record

    @classmethod
    def from_dict(cls,data):
        d=dict(data)
        o=dict(d['organism'])
        o['tissues']={name:TissueRegion(**value)
                      for name,value in o.get('tissues',{}).items()}
        d['organism']=Organism(**o)
        return cls(**d)
