"""Energy-conserving lumped heat exchange, temperature-dependent water enthalpy.
Internal-energy updates are in Joules; radiative ambient is an external bath.
"""
from __future__ import annotations
from dataclasses import dataclass
from systema.units import STEFAN_BOLTZMANN,positive
import math

@dataclass
class ThermalNode:
    name:str
    mass:float
    heat_capacity:float
    temp_k:float=293.15
    emissivity:float=.8
    area:float=1.
    def __post_init__(self):positive(self.mass);positive(self.heat_capacity)
    @property
    def energy_j(self):return self.temp_k*self.mass*self.heat_capacity
    def add_energy(self,joules):self.temp_k+=joules/(self.mass*self.heat_capacity)

@dataclass
class PhaseWater:
    """Piecewise enthalpy reference at 0°C. Solid cp=2100, liquid=4186, latent=334kJ/kg.
    Does not model evaporation; 273.15K phase plateau is represented by ice_fraction.
    """
    mass:float=1.
    enthalpy_j:float=-2100.*10.
    @property
    def temp_k(self):
        h=self.enthalpy_j/self.mass
        if h<0:return 273.15+h/2100.
        if h<=334000.:return 273.15
        return 273.15+(h-334000.)/4186.
    @property
    def ice_fraction(self):
        return min(1.,max(0.,1.-self.enthalpy_j/(334000.*self.mass)))
    def add_energy(self,q):self.enthalpy_j+=float(q)

def conduct(a:ThermalNode,b:ThermalNode,conductance_w_k:float,dt:float):
    """Exact 2-node conductive exchange. Conserves energy at arbitrary dt."""
    positive(dt);g=max(0.,conductance_w_k)
    c1=a.mass*a.heat_capacity;c2=b.mass*b.heat_capacity
    t_eq=(c1*a.temp_k+c2*b.temp_k)/(c1+c2)
    factor=math.exp(-g*(1./c1+1./c2)*dt)
    delta=(a.temp_k-b.temp_k)*factor
    a.temp_k=t_eq+(c2/(c1+c2))*delta
    b.temp_k=t_eq-(c1/(c1+c2))*delta

def radiate(node:ThermalNode,ambient_k:float,dt:float):
    """Explicit radiative exchange with per-step stability clamp."""
    q=node.emissivity*STEFAN_BOLTZMANN*node.area*(node.temp_k**4-ambient_k**4)*dt
    if q>0:q=min(q,node.mass*node.heat_capacity*max(0.,node.temp_k-ambient_k))
    node.add_energy(-q)
    return q

def convection(node:ThermalNode,ambient_k:float,h_w_m2k:float,dt:float):
    factor=math.exp(-max(0.,h_w_m2k)*node.area*dt/(node.mass*node.heat_capacity))
    node.temp_k=ambient_k+(node.temp_k-ambient_k)*factor
