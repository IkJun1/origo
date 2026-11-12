"""Retired gas gets a spatial owner with mass, chemical potential and heat."""
import copy
import math
import numpy as np
import pytest

from systema.c_chemistry.chemistry import Mixture
from systema.connections.coupling import CoupledSimulator
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.mac_fluid import IncompressibleMAC3D
from systema.m_matter.geometry import VoxelSolid
from systema.k_mechanics.mechanics import Body
from systema.t_thermal.mixture_thermal import mixture_capacity_density
from systema.c_chemistry.reactive_objects import ReactiveObject
from systema.t_thermal.thermal import PhaseWater
from systema.w_world.world import World


def retired_sim():
    world = World(1400)
    world.mechanics.gravity[:] = 0
    world.mechanics.ground_z = -100
    world.add_body(Body('fuel', [2., 2., 2.], material='wood'),
                   VoxelSolid.block((.2,.2,.2), .1, 'wood'))
    sim = CoupledSimulator(world)
    node = sim.register_thermal('fuel')
    node.temp_k = 325.
    node.area = 0
    node.emissivity = 0
    sim.attach_reactive_object('fuel', ReactiveObject(
        Mixture({'WOOD':1.e-12}), Mixture({'N2':.18,'CO2':.06, 'H2O':.04})))
    shape=(4,4,4)
    sim.fluid_fields['air'] = IncompressibleMAC3D(shape,.1,density=1.2)
    gas = sim.register_gas_field('air',diffusion_m2_s=0.)
    gas.deposit('O2',(1,1,1),.012)
    heat = HeatField3D(np.full(shape, 300.), np.full(shape,1.2),
                       np.full(shape,80.),np.full(shape,1.e-12), .1)
    sim.heat_fields['heat']=heat
    sim.link_surface_exchange('fuel','air',(1.85,1.85,1.85),0.,release_rate_per_s=0.,heat_field_id='heat')
    sim.link_mixture_thermal_transport('air','heat',80.)
    sim.link_reactive_sensible_energy('fuel','air')
    sim.enable_reactive_reference_energy()
    sim.register_phase_water('ice',PhaseWater(.05,0.))
    sim.link_phase_water('fuel','ice',0.)
    sim.step(.001)
    assert 'fuel' in sim.retired_reactive_energy
    return sim


def inventory(sim):
    return sim.tracked_reactive_mass_kg(),sim.tracked_reactive_elements(),sim.tracked_reactive_thermochemical_energy_j()


def check_inventory(before,sim):
    mass,atoms,energy=before
    assert sim.tracked_reactive_mass_kg()==pytest.approx(mass,abs=1e-10)
    assert sim.tracked_reactive_thermochemical_energy_j()==pytest.approx(energy,abs=1e-8)
    now=sim.tracked_reactive_elements()
    for element in set(atoms)|set(now):
        assert now.get(element,0.)==pytest.approx(atoms.get(element,0.),abs=1e-10)
    mix=sim.mixture_thermal_links[0]
    gas=sim.gas_fields['air']
    heat=sim.heat_fields['heat']
    assert np.allclose(heat.density*heat.cp,mixture_capacity_density(gas,mix),atol=1e-10)


def test_retired_gas_full_release_conserves_mass_elements_sensible_reference_and_fusion():
    sim=retired_sim()
    before=inventory(sim)
    gas=sim.gas_fields['air']
    cell=(2,1,1)
    pre_count=gas.total_moles('CO2')
    pre_fusion=sim.phase_water['ice'].enthalpy_j
    record=sim.release_retired_gas('fuel',cell)
    assert record['species_moles']==pytest.approx({'N2':.18,'CO2':.06,'H2O':.04})
    assert gas.total_moles('CO2')-pre_count==pytest.approx(.06)
    assert sim.reactive_objects['fuel'].gas.mass_kg==pytest.approx(0.,abs=1e-12)
    assert sim.diagnostics.retired_gas_moles_released==pytest.approx(.28)
    assert sim.diagnostics.retired_gas_sensible_to_field_j==pytest.approx(record['sensible_to_field_j'])
    assert sim.phase_water['ice'].enthalpy_j==pre_fusion
    check_inventory(before,sim)
    assert record['sensible_to_field_j']>0
    assert record['reference_to_field_j']<0
    assert sim.retired_reactive_energy['fuel'].sensible_j>=0


def test_retired_gas_partial_release_across_cells_and_restart():
    sim=retired_sim()
    original=inventory(sim)
    sim.release_retired_gas('fuel',(1,1,1),species='CO2',fraction=.3)
    check_inventory(original,sim)
    snap=copy.deepcopy(sim.to_dict())
    assert snap['version']==11
    assert snap['retired_reactive_energy']['fuel']['temperature_k']>0
    resumed=CoupledSimulator.from_dict(snap)
    for obj in (sim,resumed):
        obj.release_retired_gas('fuel',(2,2,2),species=('N2','CO2','H2O'))
        check_inventory(original,obj)
    assert resumed.tracked_reactive_thermochemical_energy_j()==pytest.approx(
        sim.tracked_reactive_thermochemical_energy_j(),abs=1e-9)
    assert resumed.gas_fields['air'].to_dict()==sim.gas_fields['air'].to_dict()
    sim.step(.002)
    resumed.step(.002)
    check_inventory(original,sim)
    assert resumed.tracked_reactive_thermochemical_energy_j()==pytest.approx(
        sim.tracked_reactive_thermochemical_energy_j(),abs=1e-8)


@pytest.mark.parametrize('kw', [
    {'species':('CO2','CO2')},
    {'species':'WOOD'},
    {'fraction':float('nan')},
    {'fraction':-1.},
    {'fraction':1.01},
    {'source_temperature_k':1000.},
])
def test_retired_release_rejects_bad_input_without_any_mutation(kw):
    sim=retired_sim()
    before=copy.deepcopy(sim.to_dict())
    with pytest.raises(ValueError):
        sim.release_retired_gas('fuel',(1,1,1),**kw)
    assert sim.to_dict()==before


def test_retired_gas_invalid_cell_and_live_body_are_rejected():
    sim=retired_sim()
    before=copy.deepcopy(sim.to_dict())
    with pytest.raises(ValueError):sim.release_retired_gas('fuel',(99,1,1))
    with pytest.raises(ValueError):sim.release_retired_gas('missing',(1,1,1))
    assert sim.to_dict()==before


def test_legacy_v9_retired_snapshot_requires_explicit_source_temperature():
    sim=retired_sim()
    original=inventory(sim)
    snapshot=copy.deepcopy(sim.to_dict())
    temperature=snapshot['retired_reactive_energy']['fuel'].pop('temperature_k')
    snapshot['version']=9
    restored=CoupledSimulator.from_dict(snapshot)
    with pytest.raises(ValueError,match='legacy retired snapshot'):
        restored.release_retired_gas('fuel',(1,1,1))
    restored.release_retired_gas('fuel',(1,1,1),source_temperature_k=temperature)
    check_inventory(original,restored)


def test_retired_release_rejects_unsynchronized_heat_capacity():
    sim=retired_sim()
    sim.gas_fields['air'].deposit('CO2',(0,0,0),.01)
    before=copy.deepcopy(sim.to_dict())
    with pytest.raises(ValueError,match='not synchronized'):
        sim.release_retired_gas('fuel',(1,1,1))
    assert sim.to_dict()==before


def test_retired_release_partial_zero_fraction_is_noop():
    sim=retired_sim()
    before=copy.deepcopy(sim.to_dict())
    moved=sim.release_retired_gas('fuel',(1,1,1),fraction=0.)
    assert moved['species_moles']=={}
    assert sim.to_dict()==before


def test_empty_retired_parcel_routes_stranded_sensible_to_heat_grid():
    sim=retired_sim()
    # Simulates complete removal of the sub-cutoff condensed residue. The
    # previously retained sensible heat must still have an owner.
    sim.reactive_objects['fuel'].condensed=Mixture()
    before=inventory(sim)
    moved=sim.release_retired_gas('fuel',(2,1,2))
    assert moved['stranded_heat_j']>0
    assert sim.retired_reactive_energy['fuel'].sensible_j==0
    check_inventory(before,sim)


def test_v10_snapshot_rejects_invalid_retired_source_temperature():
    sim=retired_sim()
    snapshot=copy.deepcopy(sim.to_dict())
    for value in (0., -1., float('nan'), float('inf')):
        payload=copy.deepcopy(snapshot)
        payload['retired_reactive_energy']['fuel']['temperature_k']=value
        with pytest.raises(ValueError,match='retired reactive energy'):
            CoupledSimulator.from_dict(payload)
