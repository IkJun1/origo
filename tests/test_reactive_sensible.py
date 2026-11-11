"""v0.11 finite-inventory sensible-energy ownership across surface gas transfers."""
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
from systema.t_thermal.mixture_thermal import mixture_capacity_density
from systema.c_chemistry.reactive_objects import ReactiveObject
from systema.c_chemistry.reactive_sensible import parcel_capacity_j_k, transfer_gas_sensible
from systema.w_world.world import World


def make_linked(*, hot=True, oxygen=.2, oxygen_flux=.08, release_rate=2., heat_fraction=.25):
    world = World(1102)
    world.mechanics.gravity[:] = 0
    world.mechanics.ground_z=-100
    world.add_body(Body('fuel',[2.,2.,2.],material='wood'),VoxelSolid.block((.2,.2,.2),.1,'wood'))
    sim=CoupledSimulator(world)
    node=sim.register_thermal('fuel')
    node.temp_k = 830. if hot else 295.
    node.area=0.;node.emissivity=0.
    sim.ambient_k=node.temp_k
    sim.attach_reactive_object('fuel',ReactiveObject(Mixture({'WOOD':10.})))
    shape=(5,5,5)
    flow=IncompressibleMAC3D(shape,.1,density=1.2)
    sim.fluid_fields['air']=flow
    gas=sim.register_gas_field('air',diffusion_m2_s=0.)
    for cell in np.ndindex(shape): gas.deposit('O2',cell,oxygen*gas.cell_volume_m3)
    heat=HeatField3D(np.full(shape,310.),np.ones(shape),np.full(shape,80.),
                     np.full(shape,1e-10),.1)
    sim.heat_fields['heat']=heat
    sim.link_surface_exchange('fuel','air',(1.75,1.75,1.75),oxygen_flux,
                              release_rate_per_s=release_rate,heat_field_id='heat',heat_fraction=heat_fraction)
    mixlink=sim.link_mixture_thermal_transport('air','heat',80.)
    sim.link_reactive_sensible_energy('fuel','air')
    return sim,gas,heat,mixlink


def total_energy(sim,heat,link):
    node=sim.thermal['fuel'];parcel=sim.reactive_objects['fuel']
    return heat.energy_j + parcel_capacity_j_k(parcel,node.heat_capacity,link)*node.temp_k


def test_transfer_sensible_withdrawal_removes_both_capacity_and_energy():
    sim,gas,heat,link=make_linked()
    cell=(1,1,1)
    before=heat.energy_j
    original_t=heat.temperature[cell]
    original_n=gas.total_moles('O2')
    actual,joules=transfer_gas_sensible(gas,heat,link,'O2',cell,-.00002)
    assert actual==pytest.approx(-.00002)
    assert joules==pytest.approx(actual*21.1*original_t)
    assert heat.temperature[cell]==pytest.approx(original_t)
    assert heat.energy_j-before==pytest.approx(joules,abs=1e-9)
    assert gas.total_moles('O2')==pytest.approx(original_n+actual)
    assert heat.capacity[cell]==pytest.approx(mixture_capacity_density(gas,link)[cell]*gas.cell_volume_m3)


def test_transfer_hot_gas_changes_temperature_by_energy_mixing():
    sim,gas,heat,link=make_linked()
    cell=(1,1,1);before=heat.energy_j
    init_t=heat.temperature[cell]
    amount=.02
    actual,joules=transfer_gas_sensible(gas,heat,link,'CO2',cell,amount,source_temperature_k=800.)
    assert actual==amount
    assert joules==pytest.approx(amount*28.5*800.)
    assert heat.energy_j-before==pytest.approx(joules,abs=1e-9)
    assert heat.temperature[cell]>init_t


def test_no_chemistry_recycles_oxygen_and_conserves_energy():
    sim,gas,heat,link=make_linked(hot=False,heat_fraction=0.)
    # If no reactions, returning the ambient oxygen at the warmer parcel
    # temperature still conserves the combined parcel+grid sensible energy.
    initial=total_energy(sim,heat,link)
    original=sim.tracked_reactive_elements()
    sim._chemical_step(.02)
    assert sim.diagnostics.chemical_events==0
    assert sim.diagnostics.reactive_sensible_from_grid_j>0
    assert sim.diagnostics.reactive_sensible_into_grid_j>0
    assert sim.diagnostics.oxygen_consumed_from_field_mol==pytest.approx(0.,abs=1e-12)
    assert total_energy(sim,heat,link)==pytest.approx(initial,rel=1e-12)
    assert sim.tracked_reactive_elements()==pytest.approx(original,abs=1e-10)
    assert sim.diagnostics.reactive_sensible_energy_residual_j==pytest.approx(0.,abs=1e-8)


def test_hot_reaction_keeps_total_energy_consistent_with_reaction_source():
    sim,gas,heat,link=make_linked(hot=True)
    before=total_energy(sim,heat,link)
    initial=sim.tracked_reactive_elements()
    sim._chemical_step(.08)
    assert sim.diagnostics.chemical_events>0
    assert sim.diagnostics.reaction_heat_j>0
    assert gas.total_moles('CO2')>0
    assert total_energy(sim,heat,link)==pytest.approx(before+sim.diagnostics.reaction_heat_j,abs=1e-7)
    assert sim.tracked_reactive_elements()==pytest.approx(initial,abs=1e-10)
    assert sim.diagnostics.reactive_sensible_energy_residual_j==pytest.approx(0.,abs=1e-8)
    assert sim.diagnostics.reaction_heat_to_field_j==pytest.approx(.25*sim.diagnostics.reaction_heat_j)
    assert np.all(heat.cp>0)


def test_full_step_energy_conserved_after_transport_and_heat_conduction():
    sim,gas,heat,link=make_linked(hot=False,oxygen_flux=0.,release_rate=0.,heat_fraction=0.)
    before=total_energy(sim,heat,link)
    sim.step(.02)
    assert total_energy(sim,heat,link)==pytest.approx(before,rel=1e-10)
    assert sim.diagnostics.species_exchange_sensible_enthalpy_j==pytest.approx(0.,abs=1e-8)


def test_link_validation_and_bad_exchange_are_non_mutating():
    sim,gas,heat,link=make_linked()
    with pytest.raises(ValueError,match='duplicate'):
        sim.link_reactive_sensible_energy('fuel','air')
    cp=heat.cp.copy();temp=heat.temperature.copy();gas_before=gas.to_dict()
    with pytest.raises(ValueError,match='positive source'):
        transfer_gas_sensible(gas,heat,link,'CO2',(1,1,1),.02,source_temperature_k=-1.)
    assert gas.to_dict()==gas_before
    assert np.array_equal(heat.cp,cp)
    assert np.array_equal(heat.temperature,temp)
    with pytest.raises(ValueError,match='finite'):
        transfer_gas_sensible(gas,heat,link,'CO2',(1,1,1),float('nan'),source_temperature_k=400.)
    sim2,_,_,_=make_linked()
    sim2.reactive_sensible_links=[]
    sim2.mixture_thermal_links=[]
    with pytest.raises(ValueError,match='matching'):
        sim2.link_reactive_sensible_energy('fuel','air')


def test_snapshot_v7_restarts_energy_link_and_v6_compatibility():
    sim,gas,heat,link=make_linked()
    sim.step(.02)
    data=copy.deepcopy(sim.to_dict())
    assert data['version']==11
    assert len(data['reactive_sensible_links'])==1
    loaded=CoupledSimulator.from_dict(data)
    assert loaded.reactive_sensible_links==sim.reactive_sensible_links
    sim.step(.01);loaded.step(.01)
    assert loaded.diagnostics.reactive_sensible_energy_residual_j==pytest.approx(sim.diagnostics.reactive_sensible_energy_residual_j,abs=1e-8)
    assert np.allclose(loaded.heat_fields['heat'].temperature,sim.heat_fields['heat'].temperature)
    assert loaded.tracked_reactive_elements()==pytest.approx(sim.tracked_reactive_elements(),abs=1e-10)
    legacy=copy.deepcopy(data)
    legacy['version']=6
    legacy.pop('reactive_sensible_links')
    old=CoupledSimulator.from_dict(legacy)
    assert old.reactive_sensible_links==[]
    assert old.to_dict()['version']==11


def test_out_of_band_species_change_is_rejected_before_partial_chemical_exchange():
    sim,gas,heat,link=make_linked()
    # Calling deposit directly bypasses the thermal transfer owner. Refuse
    # chemical exchange instead of silently creating or destroying energy.
    gas.deposit('CO2',(1,1,1),.01)
    before_gas=copy.deepcopy(gas.to_dict());before_heat=heat.temperature.copy()
    before_parcel=copy.deepcopy(sim.reactive_objects['fuel'].to_dict())
    with pytest.raises(ValueError,match='out of sync'):
        sim._chemical_step(.02)
    assert gas.to_dict()==before_gas
    assert np.array_equal(heat.temperature,before_heat)
    assert sim.reactive_objects['fuel'].to_dict()==before_parcel
