"""Reduced-order ecology. Vegetation/detritus/microbes and SEIR-like disease
aggregates use days, kg biomass, and representative species rather than cells.
Controller selects actions by utility scores, not trained animal intelligence.
"""
from __future__ import annotations
from dataclasses import dataclass,field
import math
import numpy as np
from systema.vec import v3,normalized,serial

PLANT_TYPES=('grass','tree','shrub','grain','aquatic')
ANIMAL_TYPES=('deer','horse','wolf','boar','rabbit','bird','fish','bear')
MICROBES=('decomposer','fermenter','nitrifier','pathogen')

@dataclass
class Ecology:
    vegetation_kg:float=4500.
    carrying_capacity_kg:float=25000.
    soil_water:float=.5 # normalized 0..1 water availability
    nutrient_kg:float=400.
    detritus_kg:float=100.
    decomposer_kg:float=10.
    pathogen_load:float=.001
    herbivores:float=15.
    predators:float=2.
    exposed:float=0.
    infected:float=0.
    recovered:float=0.
    def day(self,temp_k,precip_m,insolation=1.):
        # water gain/rain and evap; bounds for illustrative water bucket
        self.soil_water=float(np.clip(self.soil_water+precip_m*4-.015*max(0,temp_k-273.15)/20,0,1))
        growth_factor=np.clip((temp_k-273.15)/22,0,1.2)*np.clip(self.soil_water*2,0,1)*np.clip(insolation,0,1.5)
        growth_factor*=min(1,self.nutrient_kg/100.)
        growth=max(0.,.025*growth_factor*self.vegetation_kg*(1-self.vegetation_kg/self.carrying_capacity_kg))
        growth=min(growth,self.nutrient_kg*12.) # aggregate uptake: 1 kg nutrient supports 12 kg growth
        self.vegetation_kg+=growth;self.nutrient_kg-=growth/12
        grazing=min(self.vegetation_kg,self.herbivores*.4)
        self.vegetation_kg-=grazing;self.detritus_kg+=.4*grazing
        # prey-predator interactions; cap loss to population
        predation=min(self.herbivores,self.predators*.015)
        self.herbivores=max(0.,self.herbivores+(.012*growth_factor-.006)*self.herbivores*(1-self.herbivores/80)-predation)
        self.predators=max(0.,self.predators+0.001*predation-.002*self.predators)
        litter=self.vegetation_kg*.001
        self.vegetation_kg-=litter;self.detritus_kg+=litter
        # reduced-order microbial decomposition; returns nutrients to soil
        decomposed=min(self.detritus_kg, min(.08*self.detritus_kg, .7*self.decomposer_kg)*np.clip(self.soil_water*2,0,1))
        self.detritus_kg-=decomposed
        self.decomposer_kg=max(.001,self.decomposer_kg+decomposed*.015-self.decomposer_kg*.004)
        self.nutrient_kg+=.08*decomposed
        # representative environmental pathogen with mortality and decay
        self.pathogen_load=max(0.,self.pathogen_load*.97+self.infected*.0001)
        susceptible=max(0.,self.herbivores-self.exposed-self.infected-self.recovered)
        newly_exposed=min(susceptible,self.pathogen_load*.001*susceptible)
        becoming_infected=self.exposed*.18
        resolving=self.infected*.10
        self.exposed+=newly_exposed-becoming_infected
        self.infected+=becoming_infected-resolving
        self.recovered+=resolving*.95
        self.herbivores=max(0.,self.herbivores-resolving*.05)
        # avoid compartment totals exceeding population after ecological mortality
        total=self.exposed+self.infected+self.recovered
        if total>self.herbivores and total>0:
            scale=self.herbivores/total
            self.exposed*=scale;self.infected*=scale;self.recovered*=scale
        for x in (self.vegetation_kg,self.nutrient_kg,self.detritus_kg,self.herbivores,self.decomposer_kg):
            if not np.isfinite(x) or x<0:raise FloatingPointError('ecology unstable')
    def to_dict(self):return dict(vars(self))
    @classmethod
    def from_dict(cls,data):return cls(**data)

@dataclass
class Animal:
    id:str
    species:str='deer'
    position:np.ndarray=field(default_factory=v3)
    energy:float=.7
    hydration:float=.8
    fear:float=0.
    fatigue:float=.1
    familiarity:float=0.
    health:float=1.
    mounted:bool=False
    action:str='idle'
    def __post_init__(self):
        if self.species not in ANIMAL_TYPES:raise ValueError('unsupported animal type')
        self.position=np.asarray(self.position,dtype=float)
    def to_dict(self):
        d=dict(vars(self));d['position']=serial(self.position);return d
    @classmethod
    def from_dict(cls,d):return cls(**d)

class AnimalController:
    """Rule-based Utility AI + finite behavior execution.
    The controller does not know unobserved human intent or global hidden state.
    """
    SPEED={'deer':12.,'horse':13.,'wolf':14.,'boar':9.,'rabbit':10.,'bird':15.,'fish':5.,'bear':10.}
    def select(self,a:Animal,threat_distance=None,food_distance=None,water_distance=None):
        danger=0. if threat_distance is None else max(0.,1.-threat_distance/25.)
        scores={'flee':2.5*danger+1.5*a.fear,
                'graze':1.4*(1-a.energy)+(0 if food_distance is None else max(0.,1-food_distance/30)),
                'drink':1.4*(1-a.hydration)+(0 if water_distance is None else max(0,1-water_distance/30)),
                'rest':1.3*a.fatigue,
                'wander':.25}
        if a.mounted and a.species=='horse':scores['carry']=1.6
        if a.health<.2:scores['rest']+=1.
        return max(scores,key=scores.get)
    def move(self,a:Animal,dt,target=None,threat=None):
        a.action=self.select(a,None if threat is None else np.linalg.norm(a.position-np.asarray(threat)),None if target is None else np.linalg.norm(a.position-np.asarray(target)))
        speed=self.SPEED[a.species]*(1-a.fatigue)*max(.1,a.health)
        if a.action=='flee' and threat is not None:
            direction=normalized(a.position-np.asarray(threat));a.position+=direction*speed*dt
        elif a.action in ('graze','drink','carry') and target is not None:
            direction=normalized(np.asarray(target)-a.position);a.position+=direction*min(speed*dt,np.linalg.norm(np.asarray(target)-a.position))
        a.fatigue=float(np.clip(a.fatigue+dt*.001*(a.action in ('flee','carry'))-dt*.0003*(a.action=='rest'),0,1))
        a.energy=float(np.clip(a.energy-dt*.00015+(a.action=='graze')*dt*.005,0,1))
        return a.action
    def mount(self,a:Animal,rider_mass,animal_mass):
        if a.species!='horse' or a.familiarity<.55 or rider_mass>animal_mass*.25 or a.health<.5:
            return False
        a.mounted=True;return True
