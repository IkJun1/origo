"""v0.12: fitted chemical reference energy and finite latent-water owner."""
from __future__ import annotations

import copy
import math
import numpy as np
import pytest

from systema.c_chemistry.chemistry import Reaction, Reactor, Mixture
from systema.c_chemistry.energy_reference import (CHEMICAL_POTENTIAL_J_MOL,chemical_energy_moles,
    chemical_energy_gas_field,chemical_energy_parcel,validate_reference_reactions)
from systema.t_thermal.phase_exchange import exchange_phase_water
from systema.t_thermal.thermal import ThermalNode, PhaseWater
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.m_matter.geometry import VoxelSolid
from systema.connections.coupling import CoupledSimulator
from systema.c_chemistry.reactive_objects import ReactiveObject
from systema.f_fluids.mac_fluid import IncompressibleMAC3D
from systema.t_thermal.heat_field import HeatField3D


def build_chemistry_system(hot=True):
    world=World(222)
    world.mechanics.gravity[:]=0.
    world.mechanics.ground_z=-100.
    world.add_body(Body('fuel',[2.,2.,2.],material='wood'),VoxelSolid.block((.2,.2,.2),.1,'wood'))
    sim=CoupledSimulator(world)
    node=sim.register_thermal('fuel')
    node.area=0.;node.emissivity=0.;node.temp_k=830. if hot else 295.
    sim.attach_reactive_object('fuel',ReactiveObject(Mixture({'WOOD':10.})))
    shape=(5,5,5);dx=.1
    sim.fluid_fields['air']=IncompressibleMAC3D(shape,dx,density=1.2)
    gas=sim.register_gas_field('air',diffusion_m2_s=0.)
    for cell in np.ndindex(shape):
        gas.deposit('O2',cell,.2*gas.cell_volume_m3)
    sim.heat_fields['heat']=HeatField3D(np.full(shape,310.),np.ones(shape),np.full(shape,80.),
                                        np.full(shape,1e-10),dx)
    sim.link_surface_exchange('fuel','air',(1.75,1.75,1.75),.08,
                              release_rate_per_s=2.,heat_field_id='heat',heat_fraction=.25)
    sim.link_mixture_thermal_transport('air','heat',80.)
    sim.link_reactive_sensible_energy('fuel','air')
    sim.enable_reactive_reference_energy()
    return sim


def test_reference_energy_matches_all_five_model_reactions():
    assert validate_reference_reactions()
    assert chemical_energy_moles({'CO2':2})==pytest.approx(-787000)
    assert set(CHEMICAL_POTENTIAL_J_MOL) >= {'WOOD','O2','CO2','H2O','CuO','Fe2O3'}
    with pytest.raises(ValueError,match='unknown'):
        chemical_energy_moles({'unknown':1})
    with pytest.raises(ValueError,match='finite'):
        chemical_energy_moles({'O2':float('inf')})


def test_reaction_heat_coefficients_must_match_reference():
    bad=Reaction('incompatible_heat',{'C':1,'O2':1},{'CO2':1},650.,.02,100.)
    with pytest.raises(ValueError,match='incompatible'):
        validate_reference_reactions([bad])
    sim=build_chemistry_system()
    sim.reactor=Reactor([bad])
    with pytest.raises(ValueError,match='incompatible'):
        sim.enable_reactive_reference_energy()


def test_thermochemical_energy_conserved_without_double_counting_heat():
    sim=build_chemistry_system()
    before=sim.tracked_reactive_thermochemical_energy_j()
    before_ref=sim.tracked_reactive_reference_energy_j()
    elems=sim.tracked_reactive_elements()
    for _ in range(5):sim.step(.02)
    after=sim.tracked_reactive_thermochemical_energy_j()
    assert sim.diagnostics.reaction_heat_j>0
    assert sim.tracked_reactive_reference_energy_j() < before_ref
    assert after==pytest.approx(before,abs=2e-7)
    assert sim.diagnostics.reference_reaction_conversion_error_j==pytest.approx(0.,abs=1e-7)
    assert sim.tracked_reactive_elements()==pytest.approx(elems,abs=1e-10)


def test_chemical_reference_and_thermal_inventory_restart_consistency():
    sim=build_chemistry_system()
    sim.step(.02)
    copied=copy.deepcopy(sim.to_dict())
    assert copied['version']==11
    assert copied['reference_energy_enabled'] is True
    resumed=CoupledSimulator.from_dict(copied)
    assert resumed.tracked_reactive_thermochemical_energy_j()==pytest.approx(
        sim.tracked_reactive_thermochemical_energy_j(),abs=1e-7)
    sim.step(.02);resumed.step(.02)
    assert resumed.tracked_reactive_thermochemical_energy_j()==pytest.approx(
        sim.tracked_reactive_thermochemical_energy_j(),abs=1e-7)
    legacy=copy.deepcopy(copied)
    legacy['version']=7
    for new in ('reference_energy_enabled','phase_water','phase_water_links'):
        legacy.pop(new,None)
    old=CoupledSimulator.from_dict(legacy)
    assert not old.reference_energy_enabled and old.phase_water=={}
    assert old.to_dict()['version']==11


def test_water_fusion_plateau_and_energy_conservation():
    body=ThermalNode('body',.1,1000.,280.)
    ice=PhaseWater(mass=.05,enthalpy_j=0.)
    start=body.energy_j+ice.enthalpy_j
    q=exchange_phase_water(body,ice,500.,20.)
    assert q>0
    assert ice.temp_k==pytest.approx(273.15)
    assert 0<ice.ice_fraction<1
    assert body.temp_k>273.15
    assert body.energy_j+ice.enthalpy_j==pytest.approx(start,abs=1e-9)
    assert q==pytest.approx(ice.enthalpy_j,abs=1e-9)


def test_water_freezes_and_returns_heat_to_cold_body():
    cold=ThermalNode('body',.2,900.,260.)
    water=PhaseWater(mass=.1,enthalpy_j=.1*334000.)
    e0=cold.energy_j+water.enthalpy_j
    q=exchange_phase_water(cold,water,600.,20.)
    assert q<0
    assert 0<water.ice_fraction<1
    assert cold.temp_k>260
    assert cold.energy_j+water.enthalpy_j==pytest.approx(e0,abs=1e-8)


def test_phase_contact_zero_and_bad_inputs_do_not_mutate():
    body=ThermalNode('body',1.,1000.,310.)
    water=PhaseWater(1.,0.)
    assert exchange_phase_water(body,water,0.,10.)==0.
    initial=(body.temp_k,water.enthalpy_j)
    for g,dt in [(-1.,1.),(1.,0.),(float('inf'),1.),(1.,float('nan'))]:
        with pytest.raises(ValueError):exchange_phase_water(body,water,g,dt)
    assert (body.temp_k,water.enthalpy_j)==initial
    with pytest.raises(ValueError):exchange_phase_water(body,water,10.,1.,body_capacity_j_k=0.)


def test_phase_water_thermal_link_in_nonreactive_simulation():
    w=World(42)
    w.mechanics.gravity[:]=0.;w.mechanics.ground_z=-100.
    w.add_body(Body('heater',[0,0,3.],material='granite'))
    sim=CoupledSimulator(w)
    node=sim.register_thermal('heater');node.area=0.;node.emissivity=0.;node.temp_k=300.
    sim.register_phase_water('ice',PhaseWater(mass=.15,enthalpy_j=0.))
    sim.link_phase_water('heater','ice',300.)
    before=node.energy_j+sim.phase_water['ice'].enthalpy_j
    sim.step(.02)
    assert sim.phase_water['ice'].enthalpy_j>0
    assert node.energy_j+sim.phase_water['ice'].enthalpy_j==pytest.approx(before,abs=1e-7)
    with pytest.raises(ValueError,match='already linked'):
        sim.link_phase_water('heater','ice',1.)


def test_reaction_plus_water_fusion_total_ledger_and_snapshot():
    sim=build_chemistry_system()
    water=sim.register_phase_water('ice',PhaseWater(.04,0.))
    sim.link_phase_water('fuel','ice',200.)
    start=sim.tracked_reactive_thermochemical_energy_j()
    for _ in range(5):sim.step(.02)
    assert sim.diagnostics.reaction_heat_j>0
    assert 0<water.ice_fraction<1
    assert sim.tracked_reactive_thermochemical_energy_j()==pytest.approx(start,abs=2e-7)
    assert sim.diagnostics.phase_water_transfer_j>0
    loaded=CoupledSimulator.from_dict(sim.to_dict())
    assert loaded.phase_water['ice'].enthalpy_j==pytest.approx(water.enthalpy_j)
    before=sim.tracked_reactive_thermochemical_energy_j()
    sim.step(.03);loaded.step(.03)
    assert loaded.tracked_reactive_thermochemical_energy_j()==pytest.approx(
        sim.tracked_reactive_thermochemical_energy_j(),abs=1e-7)
    assert sim.tracked_reactive_thermochemical_energy_j()==pytest.approx(before,abs=2e-7)


def test_reference_flag_requires_link_and_phase_link_validates():
    sim=CoupledSimulator(World())
    with pytest.raises(ValueError,match='requires'):
        sim.enable_reactive_reference_energy()
    with pytest.raises(ValueError,match='invalid'):
        sim.register_phase_water('bad',PhaseWater(mass=-1.,enthalpy_j=0.))
    with pytest.raises(ValueError,match='missing'):
        sim.link_phase_water('unknown','unknown',2.)


def test_reactive_object_snapshot_mole_dictionaries_are_independent():
    parcel=ReactiveObject(Mixture({'WOOD':10.}),Mixture({'O2':3.}))
    snapshot=parcel.to_dict()
    restored=ReactiveObject.from_dict(snapshot)
    # Mutating the serialized representation must not change either owner.
    snapshot['gas']['moles']['O2']=77.
    assert parcel.gas.moles['O2']==3.
    assert restored.gas.moles['O2']==3.
    restored.condensed.moles['WOOD']=1.
    assert parcel.condensed.moles['WOOD']==10.


def test_thermochemical_demo_reports_closed_energy_and_phase_change(tmp_path):
    from systema.i_integration.demos.thermochemical_demo import run
    report=run(tmp_path/'thermochemical')
    assert abs(report['closed_subsystem_energy_error_j'])<1e-7
    assert abs(report['conversion_error_j'])<1e-7
    assert report['chemical_reference_drop_j']==pytest.approx(report['sensible_heat_generated_j'],abs=1e-7)
    assert report['water_temp_k']==pytest.approx(273.15)
    assert 0<report['water_ice_fraction']<1
    saved=CoupledSimulator.load(tmp_path/'thermochemical'/'world.json')
    assert saved.reference_energy_enabled
    assert saved.phase_water['ice'].ice_fraction==pytest.approx(report['water_ice_fraction'])
