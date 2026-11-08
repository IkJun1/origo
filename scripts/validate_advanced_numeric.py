#!/usr/bin/env python3
"""Regression invariants for advanced v0.2 CPU components; executable checks."""
from __future__ import annotations
import json,math
import numpy as np
from systema.field_solvers import HeatField3D,ElectrostaticField3D,IncompressibleMAC3D
from systema.reactive_objects import ReactiveObject
from systema.chemistry import Mixture
from systema.fem import TetModel
from systema.fracture_fem import DamageableTetMesh
from systema.regional_flux import RegionalFluxLedger
from systema.gas_transport import GasSpeciesField3D
from systema.world import World
from systema.mechanics import Body
from systema.coupling import CoupledSimulator
from systema.geometry import VoxelSolid

checks={}

def verify(name,value,maximum):
    checks[name]=dict(actual=float(value),maximum=float(maximum),pass_check=bool(np.isfinite(value) and value<=maximum))
    if not checks[name]['pass_check']:raise RuntimeError(f'failed {name}: {value} > {maximum}')

T=np.full((6,5,4),300.);T[0]=450.
heat=HeatField3D(T,np.full_like(T,1000),np.full_like(T,4000),np.full_like(T,10),.1)
e0=heat.energy_j;heat.step(10)
verify('3d_heat_relative_energy_error',abs(heat.energy_j-e0)/e0,1e-12)

flow=IncompressibleMAC3D((5,5,5),.2)
rng=np.random.default_rng(99)
flow.u[1:-1]=rng.normal(size=flow.u[1:-1].shape)
flow.v[:,1:-1]=rng.normal(size=flow.v[:,1:-1].shape)
flow.w[:,:,1:-1]=rng.normal(size=flow.w[:,:,1:-1].shape)
flow.step(.01,viscosity_m2_s=.001)
verify('3d_fluid_post_projection_max_divergence',flow.max_divergence,1e-9)

eps=np.full((5,3,3),8.8541878128e-12)
mask=np.zeros_like(eps,dtype=bool);mask[0]=True;mask[-1]=True
volts=np.zeros_like(eps);volts[-1]=20
em=ElectrostaticField3D(eps,np.zeros_like(eps),mask,volts,1.)
verify('3d_electrostatic_plate_abs_potential_error',np.max(np.abs(em.solve()[:,1,1]-np.linspace(0,20,5))),1e-9)

react=ReactiveObject(Mixture({'WOOD':10}),Mixture({'O2':60}))
elems_before=react.total_elements();mass_before=react.total_mass()
react.step(700,10)
verify('chemistry_mass_error_kg',abs(react.total_mass()-mass_before),1e-9)
verify('chemistry_max_element_error_mol',max(abs(react.total_elements()[k]-v) for k,v in elems_before.items()),1e-9)

m=TetModel.cube(2,1,1,.1);f=np.zeros_like(m.xyz);f[m.xyz[:,0]==.2,0]=1e4
fixed=np.where(m.xyz[:,0]==0)[0]
damage=DamageableTetMesh(m,1e6,.25,100,2000,damage_rate_per_s=2.)
a=damage.advance(fixed,f,.01)
assert np.all(a.damage>=0) and a.damage.max()>0
verify('tet_debris_mass_accounting_kg',abs(damage.initial_mass_kg-damage.intact_mass_kg-damage.debris_mass_kg),1e-10)

q=RegionalFluxLedger();q.seed((1,1),'water_m3',100.)
q.plan((1,1),(2,1),'water_m3',40.,3,'example');q.catch_up(10)
verify('regional_transfer_conservation_m3',abs(q.total('water_m3')-100.),1e-12)

# New reduced-order coupling: reacting solid -> closed 3D gas transport.
flow_gas=IncompressibleMAC3D((5,4,3),.2,density=1.2)
flow_gas.u[1:-1]=.25
flow_gas.v[:,1:-1]=-.15
gas=GasSpeciesField3D(flow_gas.shape,flow_gas.dx,diffusion_m2_s=1e-3)
gas.deposit('CO2',(1,1,1),2.5)
before_gas=gas.total_mass_kg
gas.step(flow_gas,.3)
verify('3d_gas_transport_relative_mass_error',abs(gas.total_mass_kg-before_gas)/before_gas,1e-12)

w=World(13)
w.add_body(Body('fuel',position=[2,2,2],material='wood'),
           solid=VoxelSolid.block((.2,.2,.2),.02,'wood'))
sim=CoupledSimulator(w)
sim.register_thermal('fuel')
sim.attach_reactive_object('fuel',ReactiveObject(Mixture({'WOOD':10}),Mixture({'O2':60})))
sim.thermal['fuel'].temp_k=800.
sim.ambient_k=800.
sim.fluid_fields['air']=IncompressibleMAC3D((3,3,3),.15,density=1.2)
sim.register_gas_field('air')
sim.link_reactive_gas('fuel','air',(1,1,1))
initial=sim.tracked_reactive_elements()
sim.step(.05)
final=sim.tracked_reactive_elements()
verify('reactive_gas_total_element_error_mol',max(abs(final[k]-n) for k,n in initial.items()),1e-10)

print(json.dumps(dict(version='0.2',total_checks=len(checks),passed_checks=sum(x['pass_check'] for x in checks.values()),checks=checks),indent=2))
