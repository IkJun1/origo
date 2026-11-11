"""Electrostatics, magnetic dipole, Faraday law and DC resistor circuits.
Finite-element Maxwell solver remains optional professional extension.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from systema.units import COULOMB_CONSTANT,MU0


def electric_force(q1,q2,r_vec,min_distance=.001):
    """Force on q2 due to q1 at displacement r = x2-x1."""
    r=np.asarray(r_vec,dtype=float)
    d=max(float(np.linalg.norm(r)),min_distance)
    return COULOMB_CONSTANT*q1*q2*r/d**3

def dipole_field(moment,displacement,min_distance=.001):
    r=np.asarray(displacement,dtype=float);d=max(np.linalg.norm(r),min_distance)
    n=r/d;m=np.asarray(moment,dtype=float)
    return MU0/(4*np.pi*d**3)*(3*n*np.dot(m,n)-m)

def induced_emf(turns,flux_now,flux_prev,dt):
    if dt<=0:raise ValueError('dt must be positive')
    return -turns*(flux_now-flux_prev)/dt

@dataclass(frozen=True)
class Resistor:
    a:str
    b:str
    ohms:float
    def __post_init__(self):
        if self.ohms<=0:raise ValueError('resistance must be positive')

class DCCircuit:
    """Nodal solve of passive resistors with at least one fixed-potential node."""
    def __init__(self):self.resistors=[];self.voltage_sources={}
    def add_resistor(self,a,b,ohms):self.resistors.append(Resistor(a,b,ohms))
    def fix_voltage(self,node,volts):self.voltage_sources[node]=float(volts)
    def solve(self):
        nodes=sorted(set(self.voltage_sources)|{r.a for r in self.resistors}|{r.b for r in self.resistors})
        if not self.voltage_sources:raise ValueError('requires reference node')
        unknown=[n for n in nodes if n not in self.voltage_sources]
        idx={n:i for i,n in enumerate(unknown)}
        a=np.zeros((len(unknown),len(unknown)));rhs=np.zeros(len(unknown))
        for r in self.resistors:
            g=1/r.ohms
            for u,v in ((r.a,r.b),(r.b,r.a)):
                if u not in idx:continue
                i=idx[u];a[i,i]+=g
                if v in idx:a[i,idx[v]]-=g
                else:rhs[i]+=g*self.voltage_sources[v]
        try:potential=np.linalg.solve(a,rhs)
        except np.linalg.LinAlgError as e:raise ValueError('disconnected/floating circuit') from e
        volt=dict(self.voltage_sources)
        volt.update({n:float(potential[i]) for n,i in idx.items()})
        currents={(r.a,r.b,i):(volt[r.a]-volt[r.b])/r.ohms for i,r in enumerate(self.resistors)}
        joule={key:amps**2*self.resistors[key[2]].ohms for key,amps in currents.items()}
        return volt,currents,joule
