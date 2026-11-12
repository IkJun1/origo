"""Balanced finite chemical network, SI mol and J. Bounded semi-implicit
reaction extents prevent negative reagents. This is *not* universal chemistry.
"""
from __future__ import annotations
from dataclasses import dataclass,field
import math
import numpy as np
from systema.units import R,nonnegative,positive

# species: formula (element counts), kg/mol
SPECIES={
 'C':({'C':1},.012011), 'O2':({'O':2},.031998),
 'CO2':({'C':1,'O':2},.044009), 'H2O':({'H':2,'O':1},.018015),
 'CH4':({'C':1,'H':4},.016043),
 'WOOD':({'C':6,'H':10,'O':5},.162141),
 'CuO':({'Cu':1,'O':1},.079545), 'Cu':({'Cu':1},.063546),
 'Fe2O3':({'Fe':2,'O':3},.159687), 'Fe':({'Fe':1},.055845),
 'N2':({'N':2},.028014),'H2':({'H':2},.002016),
}

@dataclass(frozen=True)
class Reaction:
    name:str
    reagents:dict[str,int]
    products:dict[str,int]
    activation_temp_k:float
    k_per_s:float
    heat_j_per_mol:float=0. # + releases heat, simplified reference
    def __post_init__(self):
        def atoms(side):
            out={}
            for spec,coef in side.items():
                if spec not in SPECIES:raise ValueError(f'unknown species {spec}')
                if not isinstance(coef,int) or coef<=0:raise ValueError('reaction coefficient must be positive integer')
                for element,n in SPECIES[spec][0].items():out[element]=out.get(element,0)+n*coef
            return out
        if atoms(self.reagents)!=atoms(self.products):raise ValueError(f'unbalanced reaction: {self.name}')

REACTIONS=[
 Reaction('carbon_oxidation',{'C':1,'O2':1},{'CO2':1},650.,.08,393500.),
 Reaction('methane_combustion',{'CH4':1,'O2':2},{'CO2':1,'H2O':2},750.,.18,890000.),
 Reaction('wood_combustion_aggregate',{'WOOD':1,'O2':6},{'CO2':6,'H2O':5},600.,.025,2.7e6),
 Reaction('copper_oxide_reduction',{'CuO':2,'C':1},{'Cu':2,'CO2':1},1000.,.02,-100000.),
 Reaction('iron_oxide_reduction',{'Fe2O3':2,'C':3},{'Fe':4,'CO2':3},1200.,.005,-300000.),
]

@dataclass
class Mixture:
    moles:dict[str,float]=field(default_factory=dict)
    energy_j:float=0.
    def __post_init__(self):
        for s,n in self.moles.items():
            if s not in SPECIES:raise ValueError(f'unknown chemical species: {s}')
            nonnegative(n)
    @property
    def mass_kg(self):return sum(SPECIES[s][1]*n for s,n in self.moles.items())
    def elemental_moles(self):
        out={}
        for s,n in self.moles.items():
            for elem,c in SPECIES[s][0].items():out[elem]=out.get(elem,0.)+n*c
        return out
    def add(self,other:'Mixture'):
        for s,n in other.moles.items():self.moles[s]=self.moles.get(s,0.)+n
@dataclass
class ReactionEvent:
    name:str
    extent_mol:float
    energy_j:float

class Reactor:
    def __init__(self,reactions=None):self.reactions=list(REACTIONS if reactions is None else reactions)
    def step(self,mixture:Mixture,temp_k:float,dt:float):
        if isinstance(temp_k,(bool,np.bool_)) or isinstance(dt,(bool,np.bool_)):
            raise ValueError('reactor temperature and duration must be physical values')
        temp_k=positive(temp_k,'reactor temperature');dt=nonnegative(dt,'reactor duration')
        events=[]
        for reaction in self.reactions:
            if temp_k<reaction.activation_temp_k or dt<=0:continue
            max_extent=min((mixture.moles.get(s,0.)/n for s,n in reaction.reagents.items()),default=0.)
            if max_extent<=0:continue
            # effective first-order exposure of limiting pool (not a full mechanism)
            extent=max_extent*(-math.expm1(-reaction.k_per_s*dt))
            for s,c in reaction.reagents.items():mixture.moles[s]=max(0.,mixture.moles.get(s,0.)-c*extent)
            for s,c in reaction.products.items():mixture.moles[s]=mixture.moles.get(s,0.)+c*extent
            q=extent*reaction.heat_j_per_mol
            mixture.energy_j+=q
            events.append(ReactionEvent(reaction.name,extent,q))
        return events
