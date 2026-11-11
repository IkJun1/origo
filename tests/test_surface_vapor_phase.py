"""T03/F03/F04: water phase-change mole/latent energy in real 2D/3D owners."""
import math
import numpy as np
import pytest

from systema.w_world.active_region_runtime import ActiveRegionFieldWorld
from systema.w_world.disk_region_store import DiskBackedRegionWorld
from systema.g_ecology.ecohydrology import SoilWaterGrid
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.fluids import SurfaceWater
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.w_world.region_residency import PagedRegionFieldWorld
from systema.t_thermal.surface_vapor_phase import (
    exchange_surface_vapor_phase as phase,
    phase_inventory,saturation_h2o_mol_m3,
    MOLAR_MASS_H2O_KG_MOL,LIQUID_WATER_DENSITY_KG_M3,LATENT_HEAT_J_MOL)
from systema.w_world.world import World


def world(*,temp=300.,vapor=.0,two=True):
    surface,soil,heat,gas={},{},{},{}
    for x in range(2 if two else 1):
        key=(x,0)
        s=SurfaceWater.flat(2,2,dx=1.)
        s.depth[:]=.1
        surface[key]=s
        soil[key]=SoilWaterGrid.uniform(
            (2,2),1.,infiltration_m_s=0.,
            hydraulic_diffusivity_m2_s=0.)
        heat[key]=HeatField3D(
            np.full((2,2,2),temp),np.full((2,2,2),1.2),
            np.full((2,2,2),1000.),np.full((2,2,2),1e-10),1.)
        gas[key]=GasSpeciesField3D(
            (2,2,2),1.,.0,
            {'H2O':np.full((2,2,2),vapor),
             'O2':np.full((2,2,2),.3+x*.1)})
    return ActiveRegionFieldWorld(World(925),surface,soil,heat,gas)


def conserved(sim):
    return phase_inventory(sim.surface_tiles,sim.soil_tiles,
                           sim.heat_tiles,sim.gas_tiles)


def assert_phase_closed(a,b):
    for key in ('total_water_equivalent_m3','sensible_plus_latent_j'):
        assert a[key]==pytest.approx(b[key],rel=2e-12,abs=1e-8)


def test_magnus_saturation_reference_and_invalid_temperature():
    c=float(saturation_h2o_mol_m3(293.15))
    assert c==pytest.approx(.956,rel=.025)
    assert saturation_h2o_mol_m3(np.full((2,2),300.)).shape==(2,2)
    for T in (260.,340.,math.nan,math.inf):
        with pytest.raises(ValueError,match='supported range'):
            saturation_h2o_mol_m3(T)


def test_evaporation_moves_liquid_into_real_h2o_gas_and_cools_heat():
    sim=world(two=False)
    before=conserved(sim)
    old_temp=float(sim.heat_tiles[(0,0)].temperature[0,0,0])
    old_water=sim.surface_tiles[(0,0)].volume_m3
    old_oxygen=sim.gas_tiles[(0,0)].total_moles('O2')
    result=phase(sim.surface_tiles,sim.heat_tiles,sim.gas_tiles,
                 duration_s=.1,relaxation_s_inv=.5)
    assert result['evaporated_moles']>0
    assert result['condensed_moles']==0.
    assert result['latent_energy_to_vapor_j']==pytest.approx(
        result['net_vaporized_moles']*LATENT_HEAT_J_MOL)
    assert sim.surface_tiles[(0,0)].volume_m3<old_water
    assert sim.gas_tiles[(0,0)].total_moles('H2O')>0
    assert sim.heat_tiles[(0,0)].temperature[0,0,0]<old_temp
    assert sim.gas_tiles[(0,0)].total_moles('O2')==old_oxygen
    assert_phase_closed(conserved(sim),before)
    new_water=sim.surface_tiles[(0,0)].volume_m3
    transferred=(
        (old_water-new_water)*LIQUID_WATER_DENSITY_KG_M3/
        MOLAR_MASS_H2O_KG_MOL)
    assert transferred==pytest.approx(result['net_vaporized_moles'],
                                      rel=3e-10)


def test_supersaturated_h2o_condenses_and_releases_real_latent_heat():
    sim=world(two=False,vapor=3.)
    before=conserved(sim)
    t_before=sim.heat_tiles[(0,0)].temperature[0,0,0]
    surface_before=sim.surface_tiles[(0,0)].volume_m3
    report=phase(sim.surface_tiles,sim.heat_tiles,sim.gas_tiles,
                 duration_s=.2,relaxation_s_inv=.5)
    assert report['net_vaporized_moles']<0
    assert report['evaporated_moles']==0
    assert report['condensed_moles']>0
    assert sim.surface_tiles[(0,0)].volume_m3>surface_before
    assert sim.heat_tiles[(0,0)].temperature[0,0,0]>t_before
    assert_phase_closed(conserved(sim),before)


def test_dry_surface_cannot_generate_vapor_out_of_nothing():
    sim=world(two=False)
    sim.surface_tiles[(0,0)].depth[:]=0.
    unchanged=sim.to_dict()
    result=phase(sim.surface_tiles,sim.heat_tiles,sim.gas_tiles,
                 duration_s=.1)
    assert result['net_vaporized_moles']==0.
    assert sim.to_dict()==unchanged


def test_missing_h2o_owner_or_out_of_range_temperature_is_atomic():
    sim=world(two=False)
    del sim.gas_tiles[(0,0)].concentrations['H2O']
    old=sim.to_dict()
    with pytest.raises(ValueError,match='H2O gas'):
        sim.advance(.1,local_transport=True,water_vapor_phase=True)
    assert sim.to_dict()==old
    sim=world(two=False,temp=330.)
    old=sim.to_dict()
    with pytest.raises(ValueError,match='supported range'):
        sim.advance(.1,local_transport=True,water_vapor_phase=True)
    assert sim.to_dict()==old


def test_invalid_dt_cfl_rate_and_opt_in_switch_fail_without_mutation():
    sim=world(two=False)
    old=sim.to_dict()
    for duration in (-1.,math.nan,math.inf,True):
        with pytest.raises(ValueError):
            phase(sim.surface_tiles,sim.heat_tiles,sim.gas_tiles,
                  duration_s=duration)
    for rate in (math.inf,math.nan,-.1,True):
        with pytest.raises(ValueError):
            phase(sim.surface_tiles,sim.heat_tiles,sim.gas_tiles,
                  duration_s=.1,relaxation_s_inv=rate)
    with pytest.raises(ValueError,match='CFL'):
        phase(sim.surface_tiles,sim.heat_tiles,sim.gas_tiles,
              duration_s=2.,relaxation_s_inv=1.)
    with pytest.raises(ValueError,match='local_transport=True'):
        sim.advance(.1,water_vapor_phase=True)
    with pytest.raises(ValueError,match='switches'):
        sim.advance(.1,local_transport=True,water_vapor_phase=1)
    assert sim.to_dict()==old


def test_world_clock_replay_and_diagnostic_phase_events():
    sim=world(two=False)
    prior=conserved(sim)
    output=sim.advance(.2,local_transport=True,water_vapor_phase=True,
                       trace_face_ledger=True)
    assert output['world_time_after_s']==pytest.approx(.2)
    assert output['local_half_steps'][0]['phase_exchange']['evaporated_moles']>0
    events=[e for e in sim.world.log
            if e.get('type')=='regional_phase_change']
    assert len(events)==2
    assert {e['operator_position'] for e in events}=={
        'before_boundary','after_boundary'}
    assert all(e['domain']=='surface_water_to_H2O_gas'
               and e['observed_interval_start_s']==0.
               and e['observed_interval_end_s']==pytest.approx(.2)
               and e['evaporated_moles']>0 for e in events)
    assert_phase_closed(conserved(sim),prior)
    record=sim.to_dict()
    copy=ActiveRegionFieldWorld.from_dict(record)
    assert copy.to_dict()==record
    a=sim.advance(.1,local_transport=True,water_vapor_phase=True,
                  trace_face_ledger=True)
    b=copy.advance(.1,local_transport=True,water_vapor_phase=True,
                  trace_face_ledger=True)
    assert a==b
    assert sim.to_dict()==copy.to_dict()


def test_adaptive_phase_cfl_rolls_back_and_agrees_with_manual_substeps():
    sim=world(two=False)
    original=sim.to_dict()
    with pytest.raises(ValueError,match='CFL'):
        sim.advance(1.,local_transport=True,water_vapor_phase=True,
                    phase_relaxation_s_inv=2.,
                    adaptive_boundary=True,max_boundary_substeps=1)
    assert sim.to_dict()==original
    report=sim.advance(1.,local_transport=True,water_vapor_phase=True,
                       phase_relaxation_s_inv=2.,
                       adaptive_boundary=True,trace_face_ledger=True)
    n=report['adaptive_boundary']['substeps']
    assert n>=2
    separate=ActiveRegionFieldWorld.from_dict(original)
    for _ in range(n):
        separate.advance(1./n,local_transport=True,water_vapor_phase=True,
                         phase_relaxation_s_inv=2.,
                         trace_face_ledger=True)
    assert sim.to_dict()==separate.to_dict()


def test_unloaded_disk_region_stays_reproducible_through_phase_cycles(tmp_path):
    baseline=world(two=True)
    initial=conserved(baseline)
    pager=PagedRegionFieldWorld(
        ActiveRegionFieldWorld.from_dict(baseline.to_dict()))
    pager.transition((0,0),'UNLOADED')
    disk=DiskBackedRegionWorld.create(tmp_path/'vapor-cycle',pager)
    for dt in (.08,.1,.12):
        a=baseline.advance(dt,local_transport=True,
                           water_vapor_phase=True,trace_face_ledger=True)
        b=disk.advance(dt,local_transport=True,
                       water_vapor_phase=True,trace_face_ledger=True)
        assert a['boundary']==b['boundary']
        assert a['local_half_steps']==b['local_half_steps']
        assert disk.materialized_snapshot()==baseline.to_dict()
        disk=DiskBackedRegionWorld.load(disk.root)
        assert disk.materialized_snapshot()==baseline.to_dict()
    assert disk.world_time_s==pytest.approx(.3)
    assert_phase_closed(conserved(baseline),initial)


def test_pager_phase_cannot_cull_zero_flux_without_materializing():
    pager=PagedRegionFieldWorld(world())
    pager.transition((0,0),'DORMANT')
    old=pager.to_dict()
    with pytest.raises(ValueError,match='phase changes'):
        pager.advance(.1,local_transport=True,water_vapor_phase=True,
                      cull_zero_flux=True)
    assert pager.to_dict()==old
