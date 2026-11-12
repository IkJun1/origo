"""v0.9: moving exposed faces, finite oxygen budgets, and passive gas heat.

These check limited conservation and spatial binding, not a resolved flame.
"""
from __future__ import annotations

import copy
import numpy as np
import pytest

from systema.c_chemistry.chemistry import Mixture
from systema.connections.coupling import CoupledSimulator
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.mac_fluid import IncompressibleMAC3D
from systema.m_matter.geometry import VoxelSolid
from systema.k_mechanics.mechanics import Body
from systema.c_chemistry.reactive_objects import ReactiveObject
from systema.connections.surface_coupling import exposed_face_area_by_cell, release_fraction
from systema.w_world.world import World


def make_surface_sim(*, hot=True, oxygen=.3, flux=5., emission=None, heat_fraction=.3):
    world = World(204)
    world.mechanics.gravity[:] = 0
    world.mechanics.ground_z = -100.
    # 2x2x2 occupied voxels, six visible faces in total.
    solid = VoxelSolid.block((.2, .2, .2), .1, 'wood')
    body = world.add_body(Body('fuel', position=[2., 2., 2.], material='wood'), solid)
    sim = CoupledSimulator(world)
    node = sim.register_thermal('fuel')
    node.temp_k = 850. if hot else 300.
    node.area = 0.
    node.emissivity = 0.
    sim.ambient_k = node.temp_k
    sim.attach_reactive_object('fuel', ReactiveObject(Mixture({'WOOD': 10.})))
    flow = IncompressibleMAC3D((6, 6, 6), .1, density=1.2)
    sim.fluid_fields['air'] = flow
    gas = sim.register_gas_field('air', diffusion_m2_s=0.)
    for cell in np.ndindex(flow.shape):
        gas.deposit('O2', cell, oxygen * gas.cell_volume_m3)
    heat = HeatField3D(np.full(flow.shape, node.temp_k), np.ones(flow.shape),
                       np.full(flow.shape, 1000.), np.full(flow.shape, 1e-6), flow.dx)
    sim.heat_fields['gas_temp'] = heat
    link = sim.link_surface_exchange('fuel', 'air', (1.7, 1.7, 1.7), flux, emission,
                                     heat_field_id='gas_temp', heat_fraction=heat_fraction)
    return sim, body, solid, link


def test_exposed_faces_full_block_and_one_missing_voxel():
    sim, body, solid, link = make_surface_sim()
    areas = sim._surface_areas('fuel', link)
    assert sum(areas.values()) == pytest.approx(6 * .2**2)
    cells=solid.cells.copy();cells[0, 0, 0]=False;solid.edit(cells=cells)
    reduced = sim._surface_areas('fuel', link)
    # Removing the corner voxel removes 3 exterior faces and exposes 3 interior faces.
    assert sum(reduced.values()) == pytest.approx(sum(areas.values()))
    assert reduced != areas
    # A hollow 3x3x3 volume includes inward and outward exposed surfaces.
    hollow = VoxelSolid.block((.3, .3, .3), .1, 'wood')
    cells=hollow.cells.copy();cells[1,1,1]=False;hollow.edit(cells=cells)
    assert sum(exposed_face_area_by_cell(body, hollow, (10,10,10), .1,
                                         (1.5,1.5,1.5)).values()) == pytest.approx(6*.3**2 + 6*.1**2)


def test_exposed_faces_follow_translation_rotation_and_outside_grid():
    sim, body, solid, link = make_surface_sim()
    original = sim._surface_areas('fuel', link)
    body.position[0] += .1
    moved = sim._surface_areas('fuel', link)
    assert moved != original
    assert sum(moved.values()) == pytest.approx(sum(original.values()))
    # 90 degree rotation around Z changes which cells a noncubic object touches.
    long = VoxelSolid.block((.4,.1,.1), .1, 'wood')
    sim.world.geometry['fuel'] = long
    at0 = sim._surface_areas('fuel', link)
    body.orientation[:] = np.array([2**-.5,0,0,2**-.5])
    at90 = sim._surface_areas('fuel', link)
    assert at0 != at90
    body.position[:] = 1000.
    assert sim._surface_areas('fuel', link) == {}


def test_surface_oxygen_chemical_mass_elements_and_area_bound():
    sim, body, solid, link = make_surface_sim(flux=.03)
    initial_elements = sim.tracked_reactive_elements()
    initial_mass = sim.tracked_reactive_mass_kg()
    face_area = sum(sim._surface_areas('fuel', link).values())
    dt = .1
    sim._chemical_step(dt)
    assert sim.diagnostics.chemical_events == 1
    assert 0 < sim.diagnostics.oxygen_uptake_mol <= face_area * link.oxygen_flux_mol_m2_s * dt + 1e-13
    assert 0 < sim.diagnostics.oxygen_consumed_from_field_mol <= sim.diagnostics.oxygen_uptake_mol
    assert sim.gas_fields['air'].total_moles('CO2') > 0
    assert sim.tracked_reactive_mass_kg() == pytest.approx(initial_mass, rel=1e-12)
    assert sim.tracked_reactive_elements() == pytest.approx(initial_elements, abs=1e-11)
    assert sim.diagnostics.reaction_heat_to_field_j == pytest.approx(.3*sim.diagnostics.reaction_heat_j)


def test_surface_cold_oxygen_returned_and_product_retained_outside_grid():
    sim, body, solid, link = make_surface_sim(hot=False)
    before = sim.tracked_reactive_elements()
    sim._chemical_step(.1)
    assert sim.diagnostics.oxygen_consumed_from_field_mol == pytest.approx(0., abs=1e-12)
    assert sim.tracked_reactive_elements() == pytest.approx(before, abs=1e-11)
    assert sim.reactive_objects['fuel'].gas.moles.get('O2',0.) == pytest.approx(0.)
    # A moving body outside the grid cannot inject heat or exhaust; no matter is lost.
    sim, body, _, _ = make_surface_sim()
    body.position[:] = 1000.
    before = sim.tracked_reactive_mass_kg()
    sim.reactive_objects['fuel'].gas.moles['CO2'] = .1
    sim._chemical_step(.1)
    assert sim.gas_fields['air'].total_moles('CO2') == 0.
    assert sim.reactive_objects['fuel'].gas.moles['CO2'] == pytest.approx(.1)
    assert sim.tracked_reactive_mass_kg() == pytest.approx(before+.1*.044009)


def test_rate_invariant_emission_and_surface_distribution():
    assert release_fraction(2., .4) == pytest.approx(1-np.exp(-.8))
    assert (1-release_fraction(2., .1))**4 == pytest.approx(1-release_fraction(2., .4))
    sim, body, _, link = make_surface_sim(hot=False, flux=0., emission=2.)
    sim.reactive_objects['fuel'].gas.moles['CO2'] = 1.
    sim._chemical_step(.2)
    emitted = sim.gas_fields['air'].total_moles('CO2')
    assert emitted == pytest.approx(1.-np.exp(-.4))
    assert sim.reactive_objects['fuel'].gas.moles['CO2'] == pytest.approx(np.exp(-.4))
    assert len(np.argwhere(sim.gas_fields['air'].concentrations['CO2']>0)) > 1


def test_surface_exchange_save_restore_and_previous_snapshot(tmp_path):
    sim, body, _, link = make_surface_sim()
    sim.link_gas_heat_advection('air', 'gas_temp')
    sim.link_thermal_buoyancy('air', 'gas_temp', reference_k=300.)
    sim.step(.02)
    path = tmp_path/'surface.json'
    sim.save(path)
    restored = CoupledSimulator.load(path)
    assert restored.to_dict()['version'] == 11
    assert restored.surface_exchange_links == sim.surface_exchange_links
    assert restored.gas_heat_links == sim.gas_heat_links
    assert restored.thermal_buoyancy_links == sim.thermal_buoyancy_links
    for _ in range(2):
        sim.step(.02)
        restored.step(.02)
    assert restored.tracked_reactive_elements() == pytest.approx(sim.tracked_reactive_elements())
    assert restored.heat_fields['gas_temp'].energy_j == pytest.approx(sim.heat_fields['gas_temp'].energy_j)
    old = copy.deepcopy(sim.to_dict())
    old['version'] = 4
    old.pop('surface_exchange_links')
    old.pop('gas_heat_links')
    old.pop('thermal_buoyancy_links')
    upgraded = CoupledSimulator.from_dict(old)
    assert upgraded.surface_exchange_links == []
    assert upgraded.gas_heat_links == []
    assert upgraded.thermal_buoyancy_links == []
    assert upgraded.to_dict()['version'] == 11


def test_surface_rejects_duplicate_and_incompatible_fixed_links():
    sim, _, _, _ = make_surface_sim()
    with pytest.raises(ValueError, match='duplicate surface'):
        sim.link_surface_exchange('fuel', 'air', (1.7,)*3, .1)
    with pytest.raises(ValueError, match='mutually exclusive'):
        sim.link_reactive_oxygen('fuel', 'air', (0,0,0), 1.)
    with pytest.raises(ValueError, match='mutually exclusive'):
        sim.link_reactive_gas('fuel', 'air', (0,0,0))
    with pytest.raises(ValueError, match='mutually exclusive'):
        sim.link_reaction_heat('fuel', 'gas_temp', (0,0,0))
    empty = make_surface_sim()[0]
    empty.surface_exchange_links.clear()
    for kw in [{'oxygen_flux_mol_m2_s':-1.}, {'oxygen_flux_mol_m2_s':float('nan')},
               {'oxygen_flux_mol_m2_s':1.,'heat_fraction':1.1,'heat_field_id':'gas_temp'},
               {'oxygen_flux_mol_m2_s':1.,'origin_xyz':(0.,float('inf'),0.)},
               {'oxygen_flux_mol_m2_s':1.,'release_rate_per_s':-1.}]:
        settings=dict(body_id='fuel',flow_id='air',origin_xyz=(1.7,)*3,
                      oxygen_flux_mol_m2_s=1.,heat_field_id='gas_temp')
        settings.update(kw)
        with pytest.raises(ValueError):
            empty.link_surface_exchange(**settings)


def test_heat_advection_conserves_energy_and_moves_thermal_anomaly():
    shape=(5,5,3)
    flow=IncompressibleMAC3D(shape,.1,density=1.2)
    # Discrete curl of a streamfunction -> exactly divergence free.
    psi=np.zeros((shape[0]+1,shape[1]+1,shape[2]))
    psi[2,2,1] = .01
    flow.u[1:-1]=(psi[1:-1,1:]-psi[1:-1,:-1])/.1
    flow.v[:,1:-1]=-(psi[1:,:][:,1:-1]-psi[:-1,:][:,1:-1])/.1
    assert flow.max_divergence == pytest.approx(0., abs=1e-14)
    temp=np.full(shape,300.)
    temp[1,1,1]=450.
    heat=HeatField3D(temp,np.full(shape,1.2),np.full(shape,1000.),
                     np.full(shape,1e-9),.1)
    prior=heat.energy_j
    initial=heat.temperature.copy()
    n=heat.advect_sensible_heat(flow,.08)
    assert n>0
    assert not np.allclose(initial,heat.temperature)
    assert heat.energy_j==pytest.approx(prior,rel=1e-13)
    assert heat.temperature.min()>0.


def test_heat_advection_rejects_nonuniform_capacity_divergence_and_bad_grid():
    shape=(3,3,3)
    flow=IncompressibleMAC3D(shape,.1)
    heat=HeatField3D(np.full(shape,300.),np.ones(shape),np.ones(shape),
                     np.full(shape,.01),.1)
    heat.density[1,1,1]=2.
    with pytest.raises(ValueError,match='uniform'):
        heat.advect_sensible_heat(flow,.1)
    heat.density[1,1,1]=1.
    flow.u[1]=1.
    with pytest.raises(ValueError,match='divergence-free'):
        heat.advect_sensible_heat(flow,.1)
    flow.u[1]=0.
    with pytest.raises(ValueError,match='aligned'):
        heat.advect_sensible_heat(IncompressibleMAC3D(shape,.2),.1)


def test_surface_body_complete_consumption_cleans_live_link():
    sim,_,_,_=make_surface_sim()
    sim.reactive_objects['fuel'].gas.moles['O2']=60.
    sim._chemical_step(4000.)
    assert 'fuel' not in sim.world.mechanics.bodies
    assert sim.surface_exchange_links == []
    restored=CoupledSimulator.from_dict(sim.to_dict())
    assert restored.surface_exchange_links == []


def test_boussinesq_hot_cell_generates_divergence_free_vertical_circulation():
    shape = (5,5,5)
    flow = IncompressibleMAC3D(shape, .1, density=1.2)
    temperature = np.full(shape, 300.)
    temperature[2,2,2] = 310.
    max_velocity = flow.apply_boussinesq_buoyancy(temperature,.1,reference_k=300.)
    assert max_velocity > 0.
    assert flow.max_divergence < 1e-10
    assert np.max(flow.w) > 0.
    assert temperature[2,2,2] == 310.


def test_buoyancy_thermal_feedback_link_and_invalid_parameters():
    sim,_,_,_=make_surface_sim()
    sim.link_gas_heat_advection('air','gas_temp')
    sim.link_thermal_buoyancy('air','gas_temp',reference_k=300.)
    sim.heat_fields['gas_temp'].temperature[2,2,2] = 330.
    sim.step(.02)
    assert sim.diagnostics.max_buoyancy_vertical_velocity_m_s > 0.
    assert sim.fluid_fields['air'].max_divergence < 1e-10
    with pytest.raises(ValueError,match='duplicate'):
        sim.link_thermal_buoyancy('air','gas_temp')
    bad=make_surface_sim()[0]
    for ref,beta in [(0.,None),(float('nan'),None),(300.,-1.),(300.,float('inf'))]:
        with pytest.raises(ValueError):
            bad.link_thermal_buoyancy('air','gas_temp',ref,beta)
