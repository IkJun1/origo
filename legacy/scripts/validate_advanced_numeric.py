#!/usr/bin/env python3
"""Regression invariants for advanced v0.2 CPU components; executable checks."""
from __future__ import annotations
import json,math
import numpy as np
from systema.t_thermal.heat_field import HeatField3D
from systema.e_electromagnetism.electrostatic_field import ElectrostaticField3D
from systema.f_fluids.mac_fluid import IncompressibleMAC3D
from systema.c_chemistry.reactive_objects import ReactiveObject
from systema.c_chemistry.chemistry import Mixture
from systema.s_solids.fem import TetModel
from systema.s_solids.fracture_fem import DamageableTetMesh
from systema.w_world.regional_flux import RegionalFluxLedger
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.connections.coupling import CoupledSimulator
from systema.m_matter.geometry import VoxelSolid
from systema.vec import v3
from systema.k_mechanics.voxel_contacts import world_centers, voxel_displaced_volume
from systema.connections.surface_coupling import exposed_face_area_by_cell, release_fraction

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

# v0.7: exact local voxel inertia and shape-aware contact invariants.
wshape=World(63)
wshape.mechanics.gravity=v3()
wshape.mechanics.ground_z=-100
solid=VoxelSolid.block((.4,.2,.2),.1,'wood')
beam=wshape.add_body(Body('beam',v3(2,2,2),material='wood'),solid)
old_mass=beam.mass
old_centers=world_centers(beam,solid).copy()
removed=wshape.engrave('beam',(.15,0,0),.11,1e12,'iron')
remaining=world_centers(beam,solid)
max_geom_movement=max(min(np.linalg.norm(v-old_centers,axis=1)) for v in remaining)
verify('voxel_world_coordinates_preserved_on_recenter_m',max_geom_movement,1e-10)
verify('voxel_mass_debris_balance_kg',abs(old_mass-beam.mass-removed),1e-10)
verify('voxel_inertia_tensor_sync_kg_m2',np.linalg.norm(beam.inertia_local-solid.mass_properties()[2]),1e-12)
actual_volume=solid.occupied*solid.cell_volume
verify('voxel_displacement_volume_error_m3',abs(voxel_displaced_volume(beam,solid,100.)-actual_volume),1e-12)

wa=World(64)
wa.mechanics.gravity=v3()
wa.mechanics.ground_z=-100
wa.add_body(Body('a',v3(2,2,2),v3(1,0,0),material='wood'),VoxelSolid.block((.2,.2,.2),.1,'wood'))
wa.add_body(Body('b',v3(2.17,2,2),v3(-1,0,0),material='wood'),VoxelSolid.block((.2,.2,.2),.1,'wood'))
initial_p=wa.mechanics.momentum().copy()
wa.mechanics.step(.001)
verify('voxel_voxel_impulse_momentum_error_kg_m_s',np.linalg.norm(wa.mechanics.momentum()-initial_p),1e-10)

# Rotating erosion exports the removed parcel's velocity into the debris ledger.
wcarve=World(65)
stone=VoxelSolid.block((.4,.2,.2),.1,'wood')
carved=wcarve.add_body(Body('rotor',v3(2,2,2),v3(1,2,3),material='wood',
                           angular_velocity=v3(0,0,8)),stone)
start_p=carved.mass*carved.velocity.copy()
wcarve.engrave('rotor',(.15,0,0),.11,1e12,'iron')
end_p=carved.mass*carved.velocity+np.array(wcarve.debris['wood']['momentum_kg_m_s'])
verify('voxel_carving_total_linear_momentum_error_kg_m_s',np.linalg.norm(end_p-start_p),1e-10)

# v0.8: spatial oxygen -> bounded reactor uptake -> products + local heat.
local_world=World(102)
local_world.mechanics.gravity=v3()
local_world.mechanics.ground_z=-100
local_world.add_body(Body('wood',v3(2,2,2),material='wood'),
                     VoxelSolid.block((.2,.2,.2),.02,'wood'))
local_sim=CoupledSimulator(local_world)
node=local_sim.register_thermal('wood')
node.temp_k=850.
local_sim.ambient_k=850.
node.area=0.
node.emissivity=0.
local_sim.attach_reactive_object('wood',ReactiveObject(Mixture({'WOOD':10})))
local_sim.fluid_fields['air']=IncompressibleMAC3D((3,3,3),.1,density=1.2)
local_gas=local_sim.register_gas_field('air',diffusion_m2_s=0.)
local_gas.deposit('O2',(1,1,1),.12)
local_sim.link_reactive_oxygen('wood','air',(1,1,1),.5)
local_sim.link_reactive_gas('wood','air',(1,1,1))
local_heat=HeatField3D(np.full((3,3,3),850.),np.ones((3,3,3)),
                       np.full((3,3,3),1000.),np.ones((3,3,3)),.1)
local_sim.heat_fields['local_heat']=local_heat
local_sim.link_reaction_heat('wood','local_heat',(1,1,1),.4)
local_elems_before=local_sim.tracked_reactive_elements()
heat_before=local_heat.energy_j
oxygen_before=local_gas.total_moles('O2')
local_sim._chemical_step(.2)
local_elems_after=local_sim.tracked_reactive_elements()
oxygen_after=local_gas.total_moles('O2')
q=local_sim.diagnostics.reaction_heat_j
assert local_sim.diagnostics.chemical_events>0 and q>0
verify('spatial_oxygen_element_conservation_error_mol',
       max(abs(local_elems_before.get(e,0.)-local_elems_after.get(e,0.))
           for e in set(local_elems_before)|set(local_elems_after)),1e-10)
verify('spatial_oxygen_uptake_accounting_error_mol',
       abs((oxygen_before-oxygen_after)-local_sim.diagnostics.oxygen_consumed_from_field_mol),1e-10)
verify('spatial_oxygen_heat_partition_error_j',
       abs(local_sim.diagnostics.reaction_heat_to_field_j-.4*q),1e-10)
verify('spatial_reaction_heat_grid_energy_error_j',
       abs((local_heat.energy_j-heat_before)-.4*q),1e-9)
verify('spatial_oxygen_nonnegative_minimum',max(0.,-float(np.min(local_gas.concentrations['O2']))),1e-12)

# v0.9: live voxel exposed surface mapped to finite oxygen and passive heat.
ww = World(207)
ww.mechanics.gravity = v3()
ww.mechanics.ground_z = -100.
sh = VoxelSolid.block((.2,.2,.2),.1,'wood')
rb = ww.add_body(Body('fuel',v3(2,2,2),material='wood'),sh)
cs = CoupledSimulator(ww)
nt = cs.register_thermal('fuel')
nt.temp_k=850.
nt.area=0.
nt.emissivity=0.
cs.ambient_k=850.
cs.attach_reactive_object('fuel', ReactiveObject(Mixture({'WOOD':10})))
fl = IncompressibleMAC3D((6,6,6),.1,density=1.2)
cs.fluid_fields['air']=fl
sf=cs.register_gas_field('air',diffusion_m2_s=0.)
for cell in np.ndindex(fl.shape):
    sf.deposit('O2',cell,.02)
th=HeatField3D(np.full(fl.shape,850.),np.full(fl.shape,1.2),
               np.full(fl.shape,1000.),np.full(fl.shape,1e-6),.1)
cs.heat_fields['airheat']=th
lk=cs.link_surface_exchange('fuel','air',(1.7,1.7,1.7),.05,
                            release_rate_per_s=5.,heat_field_id='airheat',heat_fraction=.4)
area0=sum(cs._surface_areas('fuel',lk).values())
verify('voxel_surface_face_area_error_m2',abs(area0-6*.2**2),1e-12)
initial_elements=cs.tracked_reactive_elements(); initial_mass=cs.tracked_reactive_mass_kg()
heat0=th.energy_j
cs._chemical_step(.1)
verify('surface_oxygen_uptake_bound_mol',
       max(0.,cs.diagnostics.surface_oxygen_uptake_mol-area0*.05*.1),1e-10)
verify('surface_reactive_total_mass_error_kg',
       abs(cs.tracked_reactive_mass_kg()-initial_mass),1e-10)
verify('surface_reactive_max_element_error_mol',
       max(abs(cs.tracked_reactive_elements().get(e,0.)-initial_elements.get(e,0.))
           for e in initial_elements),1e-10)
verify('surface_reaction_grid_heat_error_j',
       abs((th.energy_j-heat0)-cs.diagnostics.reaction_heat_to_field_j),1e-8)

ht = HeatField3D(np.full((4,4,4),300.),np.full((4,4,4),1.2),
                 np.full((4,4,4),1000.),np.full((4,4,4),1e-8),.1)
ht.temperature[1,1,1]=600.
ff=IncompressibleMAC3D((4,4,4),.1)
psi=np.zeros((5,5,4));psi[2,2,1]=.01
ff.u[1:-1]=(psi[1:-1,1:]-psi[1:-1,:-1])/.1
ff.v[:,1:-1]=-(psi[1:,:,:][:,1:-1]-psi[:-1,:,:][:,1:-1])/.1
heat_before=ht.energy_j
ht.advect_sensible_heat(ff,.1)
verify('passive_gas_heat_advection_relative_energy_error',
       abs(ht.energy_j-heat_before)/heat_before,1e-12)

bf=IncompressibleMAC3D((5,5,5),.1)
bt=np.full((5,5,5),300.);bt[2,2,2]=310.
bv=bf.apply_boussinesq_buoyancy(bt,.1,300.)
assert bv>0
verify('boussinesq_buoyancy_post_projection_divergence',bf.max_divergence,1e-10)

from systema.c_chemistry.chemistry import SPECIES
# v0.10: composition-dependent sensible energy in a closed gas box.
from systema.t_thermal.mixture_thermal import mixture_capacity_density
mix_flow=IncompressibleMAC3D((4,4,4),.1,density=1.2)
mix_psi=np.zeros((5,5,4));mix_psi[2,2,1]=.01
mix_flow.u[1:-1]=(mix_psi[1:-1,1:]-mix_psi[1:-1,:-1])/.1
mix_flow.v[:,1:-1]=-(mix_psi[1:,1:-1]-mix_psi[:-1,1:-1])/.1
mw=World(407);mt=CoupledSimulator(mw)
mt.fluid_fields['air']=mix_flow
mg=mt.register_gas_field('air',diffusion_m2_s=.002)
mg.deposit('O2',(1,1,1),.07)
mg.deposit('CO2',(2,2,1),.06)
mt.heat_fields['temp']=HeatField3D(np.full((4,4,4),310.),np.ones((4,4,4)),np.full((4,4,4),90.),np.full((4,4,4),1e-12),.1)
mt.heat_fields['temp'].temperature[1,1,1]=440.
ml=mt.link_mixture_thermal_transport('air','temp',90.)
mc0={sp:mg.total_moles(sp) for sp in mg.concentrations}
me0=mt.heat_fields['temp'].energy_j
mt.step(.05)
verify('mixture_species_mass_conservation_error_kg',
    abs(mg.total_mass_kg-sum(mc0[sp]*SPECIES[sp][1] for sp in mc0)),1e-12)
verify('mixture_energy_conservation_error_j',abs(mt.heat_fields['temp'].energy_j-me0),1e-8)
cap=mixture_capacity_density(mg,ml)
verify('mixture_effective_heat_capacity_sync_j_m3_k',
    float(np.max(abs(mt.heat_fields['temp'].density*mt.heat_fields['temp'].cp-cap))),1e-10)
mold=mt.heat_fields['temp'].energy_j;tc=mt.heat_fields['temp'].temperature[1,1,1]
mg.deposit('H2O',(1,1,1),.003)
mt.step(.01)
verify('mixture_source_sensible_enthalpy_accounting_error_j',
    abs(mt.diagnostics.species_exchange_sensible_enthalpy_j-.003*25.2*tc),1e-8)

# v0.11: paired reactive body/mixture field sensible-energy transfer.
from systema.i_integration.demos.reactive_energy_demo import run as reactive_energy_demo
transfer_report=reactive_energy_demo('output/validation_reactive_energy_numeric')
verify('reactive_sensible_total_energy_residual_j',abs(transfer_report['energy_residual_j']),1e-7)
verify('reactive_sensible_incremental_energy_residual_j',abs(transfer_report['reported_incremental_residual_j']),1e-7)
verify('reactive_sensible_element_conservation_error_mol',transfer_report['maximum_element_error_mol'],1e-10)
assert transfer_report['co2_released_mol']>0 and transfer_report['chemical_source_j']>0


# v0.12: reaction potential is converted, not an external heat source;
# fusion enthalpy carries exchanged heat across the ice/water plateau.
from systema.i_integration.demos.thermochemical_demo import run as thermochemical_demo
tr=thermochemical_demo('output/validation_thermochemical_numeric')
verify('thermochemical_closed_energy_error_j',abs(tr['closed_subsystem_energy_error_j']),1e-7)
verify('thermochemical_reference_conversion_error_j',abs(tr['conversion_error_j']),1e-7)
verify('thermochemical_fusion_temperature_error_k',abs(tr['water_temp_k']-273.15),1e-8)
verify('thermochemical_max_element_error_mol',tr['max_element_error_mol'],1e-10)
assert tr['sensible_heat_generated_j']>0 and 0<tr['water_ice_fraction']<1

# v0.13: topology retirement is not destruction of thermal/chemical owners.
from systema.i_integration.demos.retirement_demo import run as retirement_demo
retire=retirement_demo('output/validation_retirement_numeric')
verify('retired_reactive_energy_conservation_error_j',abs(retire['retirement_energy_residual_j']),1e-7)
verify('retired_reactive_mass_conservation_error_kg',abs(retire['mass_balance_error_kg']),1e-10)
verify('retired_reactive_element_conservation_error_mol',retire['max_element_error_mol'],1e-10)
verify('retired_reactive_snapshot_restart_error_j',abs(retire['restart_energy_error_j']),1e-7)
assert retire['retired_body_ids']==['fuel'] and retire['retained_fusion_ids']==['ice']

# v0.14: retiring a solid no longer strands transferable gas or its energy.
from systema.i_integration.demos.retired_gas_demo import run as retired_gas_demo
release=retired_gas_demo('output/validation_retired_gas_numeric')
verify('retired_spatial_gas_mass_error_kg',abs(release['mass_error_kg']),1e-10)
verify('retired_spatial_gas_max_element_error_mol',release['max_element_error_mol'],1e-10)
verify('retired_spatial_gas_energy_error_j',abs(release['closed_subsystem_energy_error_j']),1e-7)
verify('retired_spatial_gas_snapshot_restart_error_j',abs(release['restart_energy_error_j']),1e-7)
assert release['total_moles_released']>.27

# v0.15: heterogeneous materials share inertia, contact and topology ownership.
from systema.i_integration.demos.composite_demo import run as composite_demo
comp=composite_demo('output/validation_composite_numeric')
verify('composite_mass_conservation_error_kg',comp['total_mass_residual_kg'],1e-9)
verify('composite_linear_momentum_conservation_error_kg_m_s',
       comp['total_linear_momentum_residual_kg_m_s'],1e-9)
verify('composite_material_wood_inventory_error_kg',
       abs(comp['initial_material_kg']['wood']-comp['final_material_kg']['wood']),1e-9)
verify('composite_material_iron_inventory_error_kg',
       abs(comp['initial_material_kg']['iron']-comp['final_material_kg']['iron']),1e-9)
assert comp['all_children_registered'] and len(comp['child_ids'])==2
assert [kind for kind,_ in comp['native_backend_topology_intents']].count('remove')==1

print(json.dumps(dict(version='0.15',total_checks=len(checks),passed_checks=sum(x['pass_check'] for x in checks.values()),checks=checks),indent=2))
