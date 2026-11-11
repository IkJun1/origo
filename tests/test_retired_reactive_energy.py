"""Regression: vanishing structural solids must not destroy thermodynamic owners."""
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
from systema.t_thermal.thermal import PhaseWater
from systema.w_world.world import World


def make_depleting_sim():
    w = World(1300)
    w.mechanics.gravity[:] = 0
    w.mechanics.ground_z = -100
    w.add_body(Body('fuel', [2., 2., 2.], material='wood'),
               VoxelSolid.block((.2, .2, .2), .1, 'wood'))
    sim = CoupledSimulator(w)
    node = sim.register_thermal('fuel')
    node.temp_k = 295.
    node.area = 0.
    node.emissivity = 0.
    # Tiny structural residue, with a finite, nonreacting, trapped gas inventory.
    # The existing cutoff is 1e-12 kg; this deliberately crosses it.
    sim.attach_reactive_object('fuel', ReactiveObject(
        Mixture({'WOOD': 1.e-12}), Mixture({'N2': .25})))
    shape = (5, 5, 5)
    sim.fluid_fields['air'] = IncompressibleMAC3D(shape, .1, density=1.2)
    sim.register_gas_field('air', diffusion_m2_s=0.)
    sim.heat_fields['heat'] = HeatField3D(np.full(shape, 300.),
       np.ones(shape), np.full(shape, 80.), np.full(shape, 1.e-10), .1)
    sim.link_surface_exchange('fuel', 'air', (1.75, 1.75, 1.75),
        oxygen_flux_mol_m2_s=0., heat_field_id='heat', heat_fraction=0.)
    sim.link_mixture_thermal_transport('air', 'heat', 80.)
    sim.link_reactive_sensible_energy('fuel', 'air')
    sim.enable_reactive_reference_energy()
    ice = sim.register_phase_water('ice', PhaseWater(.04, 0.))
    sim.link_phase_water('fuel', 'ice', 200.)
    return sim


def test_retired_body_remains_tracked_and_phase_link_detaches():
    sim = make_depleting_sim()
    before = sim.tracked_reactive_thermochemical_energy_j()
    mass = sim.tracked_reactive_mass_kg()
    atoms = sim.tracked_reactive_elements()
    sim.step(.01)
    assert 'fuel' not in sim.world.mechanics.bodies
    assert 'fuel' not in sim.thermal
    assert 'fuel' in sim.reactive_objects
    assert not sim.reactive_sensible_links
    assert not sim.phase_water_links
    state = sim.retired_reactive_energy['fuel']
    assert state.sensible_j > 0.
    assert state.phase_water_ids == ('ice',)
    assert sim.tracked_reactive_thermochemical_energy_j() == pytest.approx(before, abs=1e-7)
    assert sim.tracked_reactive_mass_kg() == pytest.approx(mass, abs=1e-10)
    assert sim.tracked_reactive_elements() == pytest.approx(atoms, abs=1e-10)
    after = sim.tracked_reactive_thermochemical_energy_j()
    sim.step(.01)  # No dangling body reference during phase exchange.
    assert sim.tracked_reactive_thermochemical_energy_j() == pytest.approx(after, abs=1e-7)


def test_depleted_snapshot_restart_and_legacy_loading():
    sim = make_depleting_sim()
    sim.step(.01)
    saved = copy.deepcopy(sim.to_dict())
    assert saved['version'] == 11
    assert saved['retired_reactive_energy']['fuel']['phase_water_ids'] == ['ice']
    restored = CoupledSimulator.from_dict(saved)
    assert restored.tracked_reactive_thermochemical_energy_j() == pytest.approx(
        sim.tracked_reactive_thermochemical_energy_j(), abs=1e-7)
    for _ in range(3):
        sim.step(.01)
        restored.step(.01)
    assert restored.tracked_reactive_thermochemical_energy_j() == pytest.approx(
        sim.tracked_reactive_thermochemical_energy_j(), abs=1e-7)
    assert restored.tracked_reactive_mass_kg() == pytest.approx(sim.tracked_reactive_mass_kg())
    legacy = make_depleting_sim().to_dict()
    legacy['version'] = 8
    legacy.pop('retired_reactive_energy')
    assert CoupledSimulator.from_dict(legacy).retired_reactive_energy == {}


def test_retired_snapshots_reject_missing_reservoir_and_duplicate_owner():
    sim = make_depleting_sim()
    sim.step(.01)
    saved = sim.to_dict()
    saved['retired_reactive_energy']['fuel']['phase_water_ids'] = ['missing']
    with pytest.raises(ValueError, match='retired reactive energy'):
        CoupledSimulator.from_dict(saved)
    saved['retired_reactive_energy']['fuel']['phase_water_ids'] = ['ice']
    saved['retired_reactive_energy']['fuel']['sensible_j'] = -5.
    with pytest.raises(ValueError, match='retired reactive energy'):
        CoupledSimulator.from_dict(saved)


def test_non_energy_linked_body_phase_contact_not_dangling():
    sim = make_depleting_sim()
    sim.reactive_sensible_links.clear()
    sim.reference_energy_enabled = False
    sim.step(.01)
    assert not sim.phase_water_links
    sim.step(.01)


def test_auditable_energy_breakdown_after_retirement():
    sim = make_depleting_sim()
    pre = sim.reactive_energy_breakdown()
    assert pre['active_body_ids'] == ['fuel']
    assert pre['retired_body_ids'] == []
    assert pre['total_j'] == pytest.approx(sim.tracked_reactive_thermochemical_energy_j())
    sim.step(.01)
    ledger = sim.reactive_energy_breakdown()
    assert ledger['active_body_ids'] == []
    assert ledger['retired_body_ids'] == ['fuel']
    assert ledger['tracked_flow_ids'] == ['air']
    assert ledger['tracked_fusion_ids'] == ['ice']
    assert ledger['retired_sensible_j'] > 0
    assert ledger['total_j'] == pytest.approx(pre['total_j'], abs=1e-7)
    assert ledger['total_j'] == pytest.approx(sim.tracked_reactive_thermochemical_energy_j(), abs=1e-7)
    replay_ledger = CoupledSimulator.from_dict(sim.to_dict()).reactive_energy_breakdown()
    assert replay_ledger['total_j'] == pytest.approx(ledger['total_j'], abs=1e-7)
    assert replay_ledger['retired_body_ids'] == ledger['retired_body_ids']


def test_exactly_exhausted_parcel_dumps_unowned_heat_into_surface_grid():
    # A long, isolated chemistry step drives all the toy WOOD to products.
    # With instantaneous product emission the parcel has zero remaining cv.
    from systema.c_chemistry.chemistry import Mixture
    sim = make_depleting_sim()
    sim.reactive_objects['fuel'].condensed = Mixture({'WOOD': .0001})
    sim.reactive_objects['fuel'].gas = Mixture()
    sim.thermal['fuel'].temp_k = 830.
    gas = sim.gas_fields['air']
    for cell in np.ndindex(gas.shape):
        gas.deposit('O2', cell, .01)
    # Sync the composition-dependent heat capacity after initialization.
    from systema.t_thermal.mixture_thermal import mixture_capacity_density
    mixture = sim.mixture_thermal_links[0]
    heat = sim.heat_fields['heat']
    heat.temperature[:] = 830.
    heat.cp[:] = mixture_capacity_density(gas, mixture) / heat.density
    sim.surface_exchange_links.clear()
    sim.link_surface_exchange('fuel', 'air', (1.75, 1.75, 1.75),
                              oxygen_flux_mol_m2_s=.5, heat_field_id='heat',
                              heat_fraction=.1, release_rate_per_s=None)
    before = sim.tracked_reactive_thermochemical_energy_j()
    initial_mass = sim.tracked_reactive_mass_kg()
    sim._chemical_step(5000.)
    assert 'fuel' in sim.retired_reactive_energy
    assert sim.retired_reactive_energy['fuel'].sensible_j == pytest.approx(0., abs=1e-10)
    assert sim.reactive_objects['fuel'].condensed.mass_kg == pytest.approx(0., abs=1e-12)
    assert sim.tracked_reactive_thermochemical_energy_j() == pytest.approx(before, abs=1e-7)
    assert sim.tracked_reactive_mass_kg() == pytest.approx(initial_mass, abs=1e-10)
