"""Conservation and integration contract for reactive gas / 3D fluid coupling."""
import numpy as np
import pytest

from systema.c_chemistry.chemistry import Mixture
from systema.connections.coupling import CoupledSimulator
from systema.f_fluids.mac_fluid import IncompressibleMAC3D
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.m_matter.geometry import VoxelSolid
from systema.k_mechanics.mechanics import Body
from systema.c_chemistry.reactive_objects import ReactiveObject
from systema.w_world.world import World


def create_simulator():
    world = World(45)
    solid = VoxelSolid.block((.2, .2, .2), .02, 'wood')
    world.add_body(Body('wood', position=[2., 2., 2.], material='wood'), solid=solid)
    sim = CoupledSimulator(world)
    sim.register_thermal('wood')
    sim.attach_reactive_object('wood', ReactiveObject(Mixture({'WOOD': 10}), Mixture({'O2': 60})))
    sim.thermal['wood'].temp_k = 850.
    sim.ambient_k = 850.
    flow = IncompressibleMAC3D((5, 4, 4), .15, density=1.2)
    sim.fluid_fields['air'] = flow
    sim.register_gas_field('air', diffusion_m2_s=1e-4)
    sim.link_reactive_gas('wood', 'air', (2, 2, 2))
    return sim


def test_closed_gas_deposition_advection_and_diffusion_conserve_species():
    flow = IncompressibleMAC3D((6, 5, 4), dx=.1, density=1.2)
    flow.u[1:-1] = .4
    flow.v[:, 1:-1] = -.25
    field = GasSpeciesField3D(flow.shape, flow.dx, 2e-3)
    field.deposit('CO2', (2, 2, 2), 3.25)
    field.deposit('H2O', (3, 1, 1), 1.7)
    mass_before = field.total_mass_kg
    elements_before = field.elemental_moles()
    field.step(flow, .8)
    assert field.total_mass_kg == pytest.approx(mass_before, rel=2e-13)
    assert field.elemental_moles() == pytest.approx(elements_before, rel=2e-13)
    assert all((c >= 0).all() and np.count_nonzero(c) > 1 for c in field.concentrations.values())
    assert field.total_moles('CO2') == pytest.approx(3.25, rel=2e-13)
    assert field.total_moles('H2O') == pytest.approx(1.7, rel=2e-13)


def test_diffusion_invariant_for_uniform_gas_and_zero_velocity():
    flow = IncompressibleMAC3D((4, 4, 4), dx=.1)
    gas = GasSpeciesField3D(flow.shape, flow.dx, diffusion_m2_s=.01,
                            concentrations={'O2': np.full(flow.shape, 7.)})
    gas.step(flow, 1.)
    assert np.allclose(gas.concentrations['O2'], 7., rtol=0, atol=1e-12)


def test_reactive_combustion_releases_products_into_local_3d_gas_field():
    sim = create_simulator()
    initial_mass = sim.tracked_reactive_mass_kg()
    initial_elements = sim.tracked_reactive_elements()
    sim.step(.1)
    parcel = sim.reactive_objects['wood']
    field = sim.gas_fields['air']
    assert sim.diagnostics.chemical_events > 0
    assert sim.diagnostics.gas_moles_released > 0
    assert field.total_moles('CO2') > 0
    assert field.total_moles('H2O') > 0
    assert parcel.gas.moles.get('CO2', 0) == pytest.approx(0)
    assert parcel.gas.moles['O2'] > 0  # oxygen supply still owned by reactor parcel
    assert sim.tracked_reactive_mass_kg() == pytest.approx(initial_mass, rel=5e-13)
    assert sim.tracked_reactive_elements() == pytest.approx(initial_elements, rel=5e-13)
    assert sim.diagnostics.gas_transport_substeps >= 2

    # Conserves across multiple reaction / transport / storage iterations.
    for _ in range(10):
        sim.step(.1)
    assert sim.tracked_reactive_mass_kg() == pytest.approx(initial_mass, rel=5e-13)
    assert sim.tracked_reactive_elements() == pytest.approx(initial_elements, rel=5e-13)
    assert sim.gas_fields['air'].total_moles('CO2') > 0


def test_reactive_gas_snapshot_roundtrip_and_continuation(tmp_path):
    sim = create_simulator()
    for _ in range(4): sim.step(.05)
    saved = tmp_path / 'gas_world.json'
    sim.save(saved)
    loaded = CoupledSimulator.load(saved)
    assert loaded.to_dict()['version'] == 11
    assert loaded.gas_source_links == sim.gas_source_links
    assert loaded.tracked_reactive_mass_kg() == pytest.approx(sim.tracked_reactive_mass_kg())
    assert loaded.tracked_reactive_elements() == pytest.approx(sim.tracked_reactive_elements())
    assert set(loaded.gas_fields['air'].concentrations) == {'CO2', 'H2O'}
    for species in ('CO2', 'H2O'):
        assert np.array_equal(loaded.gas_fields['air'].concentrations[species],
                              sim.gas_fields['air'].concentrations[species])
    for _ in range(2):
        sim.step(.05)
        loaded.step(.05)
    assert loaded.tracked_reactive_elements() == pytest.approx(sim.tracked_reactive_elements())
    for species in ('CO2', 'H2O'):
        assert np.allclose(loaded.gas_fields['air'].concentrations[species],
                           sim.gas_fields['air'].concentrations[species], rtol=1e-12, atol=1e-12)


def test_gas_validation_and_double_link_rejection():
    sim = create_simulator()
    with pytest.raises(ValueError, match='duplicate'):
        sim.link_reactive_gas('wood', 'air', (1, 1, 1))
    with pytest.raises(ValueError, match='unknown'):
        sim.link_reactive_gas('missing', 'air', (0, 0, 0))
    with pytest.raises(ValueError, match='cell outside'):
        sim.link_reactive_gas('wood', 'air', (999, 0, 0))
    with pytest.raises(ValueError, match='gas'):
        sim.link_reactive_gas('wood', 'air', (0, 0, 0), species=('WOOD',))
    with pytest.raises(ValueError, match='fraction'):
        sim.link_reactive_gas('wood', 'air', (0, 0, 0), release_fraction=1.5)
    with pytest.raises(ValueError, match='already'):
        sim.register_gas_field('air')
    gas = GasSpeciesField3D((3, 3, 3), .1)
    with pytest.raises(ValueError, match='supported'):
        gas.deposit('WOOD', (0, 0, 0), 3.)
    with pytest.raises(ValueError, match='cell outside'):
        gas.deposit('O2', (5, 0, 0), 3.)
    with pytest.raises(ValueError, match='nonnegative'):
        gas.deposit('O2', (0, 0, 0), -1.)
    with pytest.raises(ValueError, match='shape and pitch'):
        gas.step(IncompressibleMAC3D((4, 4, 4), .1), 1.)
    with pytest.raises(ValueError, match='positive'):
        gas.step(IncompressibleMAC3D((3, 3, 3), .1), 0.)


def test_previous_v2_snapshot_still_loads_without_gas_fields():
    sim = CoupledSimulator(World(1))
    data = sim.to_dict()
    data['version'] = 2
    data.pop('gas_fields')
    data.pop('gas_source_links')
    loaded = CoupledSimulator.from_dict(data)
    assert not loaded.gas_fields
    assert loaded.to_dict()['version'] == 11
