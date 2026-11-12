"""Spatial oxygen feedback and localized reaction-heat coupling invariants.

These validate the reduced-order exchange contract, NOT a resolved combustion
front or heat-advection CFD model.
"""
import copy

import numpy as np
import pytest

from systema.c_chemistry.chemistry import Mixture
from systema.connections.coupling import CoupledSimulator
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.mac_fluid import IncompressibleMAC3D
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.m_matter.geometry import VoxelSolid
from systema.k_mechanics.mechanics import Body
from systema.c_chemistry.reactive_objects import ReactiveObject
from systema.w_world.world import World


def setup_fuel(*, hot=True, oxygen=0.1, uptake_rate=0.2, heat_fraction=None):
    w = World(91)
    w.mechanics.gravity[:] = 0.
    w.mechanics.ground_z = -100.
    solid = VoxelSolid.block((.2, .2, .2), .02, 'wood')
    w.add_body(Body('wood', position=[2, 2, 2], material='wood'), solid=solid)
    sim = CoupledSimulator(w)
    node = sim.register_thermal('wood')
    node.temp_k = 850. if hot else 300.
    node.emissivity = 0.
    node.area = 0.
    sim.ambient_k = node.temp_k
    sim.attach_reactive_object('wood', ReactiveObject(Mixture({'WOOD': 10.})))
    sim.fluid_fields['air'] = IncompressibleMAC3D((3, 3, 3), .1, density=1.2)
    gas = sim.register_gas_field('air', diffusion_m2_s=0.)
    gas.deposit('O2', (1, 1, 1), oxygen)
    sim.link_reactive_gas('wood', 'air', (1, 1, 1))
    if uptake_rate is not None:
        sim.link_reactive_oxygen('wood', 'air', (1, 1, 1), uptake_rate)
    if heat_fraction is not None:
        temp = np.full((3, 3, 3), node.temp_k)
        sim.heat_fields['thermal_air'] = HeatField3D(temp, np.ones_like(temp),
            np.full_like(temp, 1000.), np.zeros_like(temp)+1e-8, .1)
        sim.link_reaction_heat('wood', 'thermal_air', (1, 1, 1), heat_fraction)
    return sim


def test_gas_withdraw_is_bounded_and_preserves_nonnegativity():
    gas = GasSpeciesField3D((3, 3, 3), .2, diffusion_m2_s=0.)
    gas.deposit('O2', (1, 1, 1), .4)
    assert gas.withdraw('O2', (1, 1, 1), .1) == pytest.approx(.1)
    assert gas.total_moles('O2') == pytest.approx(.3)
    assert gas.withdraw('O2', (1, 1, 1), 8.) == pytest.approx(.3)
    assert gas.withdraw('O2', (1, 1, 1), 1.) == pytest.approx(0.)
    assert gas.total_moles('O2') == pytest.approx(0.)
    assert np.all(gas.concentrations['O2'] >= 0)
    assert gas.withdraw('H2O', (0, 0, 0), 5.) == 0.
    for amount in (-1., np.nan, np.inf):
        with pytest.raises(ValueError, match='nonnegative'):
            gas.withdraw('O2', (1, 1, 1), amount)
    with pytest.raises(ValueError, match='outside'):
        gas.withdraw('O2', (-1, 0, 0), 1.)


def test_spatial_oxygen_starts_and_limits_combustion_without_losing_elements():
    sim = setup_fuel(oxygen=.03, uptake_rate=.2)
    initial_elements = sim.tracked_reactive_elements()
    initial_mass = sim.tracked_reactive_mass_kg()
    initial_oxygen = sim.gas_fields['air'].total_moles('O2')
    sim.step(.1)
    assert sim.diagnostics.chemical_events == 1
    assert 0 < sim.diagnostics.oxygen_consumed_from_field_mol <= .02
    assert sim.diagnostics.oxygen_uptake_mol == pytest.approx(.02)
    assert sim.gas_fields['air'].total_moles('O2') < initial_oxygen
    assert sim.gas_fields['air'].total_moles('CO2') > 0
    assert sim.reactive_objects['wood'].gas.moles.get('O2', 0.) == pytest.approx(0.)
    assert sim.tracked_reactive_elements() == pytest.approx(initial_elements, rel=1e-12, abs=1e-12)
    assert sim.tracked_reactive_mass_kg() == pytest.approx(initial_mass, rel=1e-12)


def test_no_spatial_oxygen_no_combustion():
    sim = setup_fuel(oxygen=0., uptake_rate=.2)
    sim.step(.2)
    assert sim.diagnostics.chemical_events == 0
    assert sim.diagnostics.oxygen_consumed_from_field_mol == 0
    assert sim.gas_fields['air'].total_moles('CO2') == 0


def test_cold_oxygen_is_returned_not_permanently_accumulated():
    sim = setup_fuel(hot=False, oxygen=.1, uptake_rate=2.)
    before = sim.tracked_reactive_elements()
    sim.step(.2)
    assert sim.diagnostics.chemical_events == 0
    assert sim.diagnostics.oxygen_consumed_from_field_mol == pytest.approx(0., abs=1e-14)
    assert sim.gas_fields['air'].total_moles('O2') == pytest.approx(.1, abs=1e-14)
    assert sim.reactive_objects['wood'].gas.moles.get('O2', 0.) == pytest.approx(0., abs=1e-14)
    assert sim.tracked_reactive_elements() == pytest.approx(before, abs=1e-12)


def test_reaction_heat_partition_conserves_generated_source_energy():
    fraction = .65
    sim = setup_fuel(oxygen=.1, uptake_rate=1., heat_fraction=fraction)
    heat_field = sim.heat_fields['thermal_air']
    node = sim.thermal['wood']
    energy_before = heat_field.energy_j
    temp_before = node.temp_k
    capacity_before = node.mass * node.heat_capacity
    sim._chemical_step(.1)
    q = sim.diagnostics.reaction_heat_j
    assert q > 0
    assert sim.diagnostics.reaction_heat_to_field_j == pytest.approx(fraction*q)
    assert heat_field.energy_j - energy_before == pytest.approx(fraction*q, abs=1e-10)
    assert (node.temp_k - temp_before) * capacity_before == pytest.approx((1.-fraction)*q, abs=1e-8)
    assert heat_field.temperature[1, 1, 1] > temp_before


def test_localized_heat_cell_validation_leaves_thermal_state_unchanged():
    temp = np.full((3, 3, 3), 300.)
    heat = HeatField3D(temp, np.ones_like(temp), np.full_like(temp, 1000.),
                       np.ones_like(temp), .1)
    energy = heat.energy_j
    heat.add_cell_heat_j((1, 1, 1), 15.)
    assert heat.energy_j - energy == pytest.approx(15., abs=1e-12)
    assert heat.temperature[0, 0, 0] == pytest.approx(300.)
    for cell in [(-1, 0, 0), (False, 0, 0), (3, 0, 0)]:
        with pytest.raises(ValueError, match='outside'):
            heat.add_cell_heat_j(cell, 1.)
    prior = heat.energy_j
    with pytest.raises(ValueError, match='invalid absolute'):
        heat.add_cell_heat_j((1, 1, 1), -1e6)
    assert heat.energy_j == prior


def test_coupling_link_input_validation_and_uniqueness():
    sim = setup_fuel(heat_fraction=.2)
    with pytest.raises(ValueError, match='duplicate'):
        sim.link_reactive_oxygen('wood', 'air', (1, 1, 1), 2.)
    with pytest.raises(ValueError, match='unknown'):
        sim.link_reactive_oxygen('bad', 'air', (1, 1, 1), 2.)
    with pytest.raises(ValueError, match='unknown'):
        sim.link_reactive_oxygen('wood', 'bad', (1, 1, 1), 2.)
    with pytest.raises(ValueError, match='outside'):
        setup_fuel(uptake_rate=None).link_reactive_oxygen('wood', 'air', (4, 4, 4), 1.)
    with pytest.raises(ValueError, match='positive'):
        setup_fuel(uptake_rate=None).link_reactive_oxygen('wood', 'air', (0, 0, 0), np.inf)
    with pytest.raises(ValueError, match='duplicate'):
        sim.link_reaction_heat('wood', 'thermal_air', (1, 1, 1), .8)
    with pytest.raises(ValueError, match='fraction'):
        sim2 = setup_fuel()
        sim2.heat_fields['h'] = sim.heat_fields['thermal_air']
        sim2.link_reaction_heat('wood', 'h', (1, 1, 1), 1.5)


def test_coupled_oxygen_thermal_snapshot_restart(tmp_path):
    sim = setup_fuel(oxygen=.12, uptake_rate=.4, heat_fraction=.5)
    for _ in range(3):
        sim.step(.02)
    p = tmp_path / 'coupled.json'
    sim.save(p)
    replay = CoupledSimulator.load(p)
    assert replay.to_dict()['version'] == 11
    assert replay.oxygen_links == sim.oxygen_links
    assert replay.reaction_heat_links == sim.reaction_heat_links
    assert replay.tracked_reactive_elements() == pytest.approx(sim.tracked_reactive_elements())
    assert replay.heat_fields['thermal_air'].energy_j == pytest.approx(sim.heat_fields['thermal_air'].energy_j)
    for _ in range(2):
        sim.step(.02)
        replay.step(.02)
    assert replay.tracked_reactive_mass_kg() == pytest.approx(sim.tracked_reactive_mass_kg())
    assert replay.tracked_reactive_elements() == pytest.approx(sim.tracked_reactive_elements())
    assert np.allclose(replay.gas_fields['air'].concentrations['O2'], sim.gas_fields['air'].concentrations['O2'])
    assert replay.heat_fields['thermal_air'].energy_j == pytest.approx(sim.heat_fields['thermal_air'].energy_j)


def test_v3_snapshot_compatible_with_v4_loader_without_new_links():
    sim = setup_fuel()
    state = copy.deepcopy(sim.to_dict())
    state['version'] = 3
    for name in ('oxygen_links', 'reaction_heat_links'):
        state.pop(name)
    loaded = CoupledSimulator.from_dict(state)
    assert loaded.to_dict()['version'] == 11
    assert loaded.oxygen_links == []
    assert loaded.reaction_heat_links == []


def test_two_reactors_sharing_a_cell_never_overdraw_oxygen():
    sim = setup_fuel(oxygen=.01, uptake_rate=10.)
    solid = VoxelSolid.block((.2, .2, .2), .02, 'wood')
    sim.world.add_body(Body('wood2', position=[3., 3., 2.], material='wood'), solid=solid)
    node2 = sim.register_thermal('wood2')
    node2.temp_k = 850.
    node2.area = 0.
    node2.emissivity = 0.
    sim.attach_reactive_object('wood2', ReactiveObject(Mixture({'WOOD': 10.})))
    sim.link_reactive_oxygen('wood2', 'air', (1, 1, 1), 10.)
    sim.link_reactive_gas('wood2', 'air', (1, 1, 1))
    before = sim.tracked_reactive_elements()
    sim.step(.1)
    assert sim.diagnostics.chemical_events == 2
    assert sim.diagnostics.oxygen_uptake_mol <= .02 + 1e-12  # recycling before second draw
    assert sim.gas_fields['air'].total_moles('O2') >= 0
    assert sim.tracked_reactive_elements() == pytest.approx(before, abs=1e-12)


def test_burned_out_body_removes_links_before_snapshot_restart(tmp_path):
    sim = setup_fuel(heat_fraction=.2)
    sim.reactive_objects['wood'].gas.moles['O2'] = 60.
    sim._chemical_step(4000.)
    assert 'wood' not in sim.world.mechanics.bodies
    assert sim.oxygen_links == []
    assert sim.reaction_heat_links == []
    assert sim.gas_source_links == []
    file = tmp_path / 'burned.json'
    sim.save(file)
    saved = CoupledSimulator.load(file)
    assert saved.oxygen_links == []
    assert saved.tracked_reactive_mass_kg() == pytest.approx(sim.tracked_reactive_mass_kg())
