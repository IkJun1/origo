"""W04/F04: real gas inventory crosses signed, volume-balanced region wind faces.

Prescribed closed *regional* air-volume balance is an explicit reduced-order
boundary condition. Molecules travel between real GasSpeciesField3D owners,
never a duplicate tracer ledger, and wind/event state survives cold snapshots.
"""
import copy
import math
import numpy as np
import pytest

from systema.w_world.active_region_runtime import ActiveRegionFieldWorld
from systema.w_world.disk_region_store import DiskBackedRegionWorld
from systema.g_ecology.ecohydrology import SoilWaterGrid
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.fluids import SurfaceWater
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.w_world.inter_region_wind import (
    RegionalWindFace,exchange_wind_gas_region_boundaries,
    validate_wind_network)
from systema.w_world.region_residency import PagedRegionFieldWorld
from systema.w_world.world import World


def interface(velocity=.4):
    return RegionalWindFace((0,0),(1,0),
                            ((velocity,velocity),(-velocity,-velocity)))


def make_world(velocity=.4):
    surface,soil,heat,gas={},{},{},{}
    for x in (0,1):
        key=(x,0)
        surface[key]=SurfaceWater.flat(2,2,dx=1.)
        soil[key]=SoilWaterGrid.uniform(
            (2,2),1.,infiltration_m_s=0.,hydraulic_diffusivity_m2_s=0.)
        heat[key]=HeatField3D(
            np.full((2,2,2),300.),np.ones((2,2,2)),
            np.full((2,2,2),1000.),np.full((2,2,2),1e-9),1.)
        if x==0:
            oxygen=np.zeros((2,2,2))
            oxygen[-1,0,:]=1.
            gas[key]=GasSpeciesField3D((2,2,2),1.,0.,{'O2':oxygen})
        else:
            carbon=np.zeros((2,2,2))
            carbon[0,1,:]=2.
            gas[key]=GasSpeciesField3D((2,2,2),1.,0.,{'CO2':carbon})
    return ActiveRegionFieldWorld(
        World(714),surface,soil,heat,gas,wind_faces=(interface(velocity),))


def stocks(sim):
    return {
        name:sum(g.total_moles(name) for g in sim.gas_tiles.values())
        for name in ('O2','CO2')}


def test_immutable_wind_checkpoint_and_signed_face_belongs_to_valid_adjacent_pair():
    f=interface()
    baseline=f.to_dict()
    assert RegionalWindFace.from_dict(baseline)==f
    baseline['velocity_m_s'][0][0]=999.
    assert f.velocity_m_s[0][0]==.4
    for pair in (((1,1),(0,1)),((0,0),(2,0)),((63,0),(64,0))):
        with pytest.raises(ValueError,match='region'):
            RegionalWindFace(pair[0],pair[1],((.4,.4),(-.4,-.4)))
    with pytest.raises(ValueError,match='finite'):
        RegionalWindFace((0,0),(1,0),((.4,math.nan),(-.4,-.4)))


def test_explicit_wind_moves_actual_o2_co2_both_directions_and_keeps_moles():
    sim=make_world()
    before=stocks(sim)
    oxygen_a=float(sim.gas_tiles[(0,0)].concentrations['O2'][-1,0,0])
    carbon_b=float(sim.gas_tiles[(1,0)].concentrations['CO2'][0,1,0])
    report=exchange_wind_gas_region_boundaries(
        sim.gas_tiles,sim.wind_faces,duration_s=.25,trace_faces=True)
    assert report['velocity_network']['face_count']==1
    assert report['velocity_network']['max_volume_imbalance_m3_s']==pytest.approx(0.)
    assert sim.gas_tiles[(0,0)].concentrations['O2'][-1,0,0]==pytest.approx(
        oxygen_a*(1-.4*.25))
    assert sim.gas_tiles[(1,0)].concentrations['O2'][0,0,0]==pytest.approx(.1)
    assert sim.gas_tiles[(1,0)].concentrations['CO2'][0,1,0]==pytest.approx(
        carbon_b*(1-.4*.25))
    assert sim.gas_tiles[(0,0)].concentrations['CO2'][-1,1,0]==pytest.approx(.2)
    assert stocks(sim)==pytest.approx(before,rel=2e-12)
    r=report['face_transfers']
    assert {(x['species'],tuple(x['source_region']),tuple(x['target_region']))
            for x in r}=={
        ('O2',(0,0),(1,0)),('CO2',(1,0),(0,0))}
    for species in ('O2','CO2'):
        assert sum(x['quantity'] for x in r if x['species']==species)==pytest.approx(
            report['transported_moles'][species])


def test_wind_history_is_in_world_clock_and_snapshot_and_not_in_heat():
    sim=make_world()
    start=stocks(sim)
    heat_before={k:v.to_dict() for k,v in sim.heat_tiles.items()}
    out=sim.advance(.2,trace_face_ledger=True)
    wind=out['boundary']['wind_gas']
    assert wind['active_face_cells']==4
    events=[e for e in sim.world.log if e.get('domain')=='wind_gas_species']
    assert len(events)==len(wind['face_transfers'])
    assert {e['resource'] for e in events}=={'O2','CO2'}
    assert all(e['derived_from']=='prescribed_balanced_wind_face_solver' and
               e['observed_interval_start_s']==0. and
               e['observed_interval_end_s']==pytest.approx(.2)
               for e in events)
    assert stocks(sim)==pytest.approx(start,rel=2e-12)
    # The new wind boundary is explicitly species-only; heat does NOT cross.
    assert {k:v.to_dict() for k,v in sim.heat_tiles.items()}==heat_before
    checkpoint=sim.to_dict()
    assert len(checkpoint['wind_faces'])==1
    assert ActiveRegionFieldWorld.from_dict(checkpoint).to_dict()==checkpoint
    resumed=ActiveRegionFieldWorld.from_dict(checkpoint)
    assert sim.advance(.15,trace_face_ledger=True)==resumed.advance(
        .15,trace_face_ledger=True)
    assert sim.to_dict()==resumed.to_dict()


def test_unbalanced_or_duplicate_wind_cannot_create_or_remove_air_inventory():
    sim=make_world()
    before=sim.to_dict()
    broken=RegionalWindFace((0,0),(1,0),((.4,.4),(-.1,-.1)))
    with pytest.raises(ValueError,match='volume is not balanced'):
        exchange_wind_gas_region_boundaries(
            sim.gas_tiles,(broken,),duration_s=.1)
    assert sim.to_dict()==before
    with pytest.raises(ValueError,match='duplicate wind face'):
        validate_wind_network((interface(),interface()),
                              sim.gas_tiles,(2,2,2),1.)
    assert sim.to_dict()==before
    with pytest.raises(ValueError,match='duplicate regional wind'):
        ActiveRegionFieldWorld(
            sim.world,sim.surface_tiles,sim.soil_tiles,sim.heat_tiles,
            sim.gas_tiles,wind_faces=(interface(),interface()))


def test_cfl_bad_dt_invalid_face_shape_and_invalid_boundary_duration_are_atomic():
    sim=make_world(velocity=2.)
    before=sim.to_dict()
    with pytest.raises(ValueError,match='CFL'):
        sim.advance(.5)
    assert sim.to_dict()==before
    for dt in (math.inf,math.nan,-1.,True,'invalid'):
        with pytest.raises(ValueError):
            exchange_wind_gas_region_boundaries(
                sim.gas_tiles,sim.wind_faces,duration_s=dt)
    invalid=RegionalWindFace((0,0),(1,0),
                             ((.4,.4,.4),(-.4,-.4,-.4)))
    with pytest.raises(ValueError,match='cross section mismatch'):
        exchange_wind_gas_region_boundaries(
            sim.gas_tiles,(invalid,),duration_s=.1)
    assert sim.to_dict()==before


def test_adaptive_cfl_retries_without_ghost_events_and_matches_manual_steps():
    one=make_world(velocity=2.)
    original=one.to_dict()
    with pytest.raises(ValueError,match='CFL'):
        one.advance(.5,adaptive_boundary=True,max_boundary_substeps=1,
                    trace_face_ledger=True)
    assert one.to_dict()==original
    r=one.advance(.5,adaptive_boundary=True,trace_face_ledger=True)
    assert r['adaptive_boundary']['substeps']==2
    assert r['adaptive_boundary']['integrated_absolute_flux'][
        'wind_species_moles']['O2']>0.
    manual=ActiveRegionFieldWorld.from_dict(original)
    for _ in range(2):
        manual.advance(.25,trace_face_ledger=True)
    assert one.to_dict()==manual.to_dict()
    accepted=sum(len(x['wind_gas']['face_transfers'])
                 for x in r['adaptive_boundary']['boundary_reports'])
    assert len([e for e in one.world.log if e.get('domain')=='wind_gas_species'])==accepted


def test_cold_region_disk_replay_preserves_physical_wind_and_gas_species(tmp_path):
    full=make_world()
    pager=PagedRegionFieldWorld(
        ActiveRegionFieldWorld.from_dict(full.to_dict()))
    pager.transition((0,0),'UNLOADED')
    saved=DiskBackedRegionWorld.create(tmp_path/'wind-gas',pager)
    initial=stocks(full)
    for dt in (.1,.2,.15):
        a=full.advance(dt,local_transport=True,adaptive_boundary=True,
                       trace_face_ledger=True)
        b=saved.advance(dt,local_transport=True,adaptive_boundary=True,
                        trace_face_ledger=True)
        assert a['adaptive_boundary']==b['adaptive_boundary']
        assert saved.materialized_snapshot()==full.to_dict()
        saved=DiskBackedRegionWorld.load(saved.root)
        assert saved.materialized_snapshot()==full.to_dict()
    assert stocks(full)==pytest.approx(initial,rel=2e-12)
    assert saved.world_time_s==pytest.approx(.45)
    assert saved.materialized_snapshot()['wind_faces']==[
        interface().to_dict()]


def test_pager_cannot_prove_wind_zero_when_faces_are_prescribed():
    pager=PagedRegionFieldWorld(make_world())
    pager.transition((0,0),'UNLOADED')
    state=pager.to_dict()
    with pytest.raises(ValueError,match='wind boundary forcing'):
        pager.advance(.1,cull_zero_flux=True)
    assert pager.to_dict()==state


def test_four_region_clockwise_closed_stream_reproducible_independent_of_order():
    base=make_world()
    surf={};soil={};heat={};gas={}
    for x in (0,1):
        for y in (0,1):
            key=(x,y)
            src=(x,0)
            surf[key]=SurfaceWater.from_dict(base.surface_tiles[src].to_dict()) if hasattr(
                SurfaceWater,'from_dict') else SurfaceWater.flat(2,2,1.)
            soil[key]=SoilWaterGrid.from_dict(base.soil_tiles[src].to_dict())
            heat[key]=HeatField3D.from_dict(base.heat_tiles[src].to_dict())
            gas[key]=GasSpeciesField3D(
                (2,2,2),1.,0.,
                {'O2':np.full((2,2,2),1. if key==(0,0) else 0.)})
    plus=((.3,.3),(.3,.3))
    minus=tuple(tuple(-v for v in row) for row in plus)
    faces=(
        RegionalWindFace((0,0),(1,0),plus),
        RegionalWindFace((1,0),(1,1),plus),
        RegionalWindFace((0,1),(1,1),minus),
        RegionalWindFace((0,0),(0,1),minus),
    )
    w1=ActiveRegionFieldWorld(World(732),surf,soil,heat,gas,wind_faces=faces)
    w2=ActiveRegionFieldWorld.from_dict(w1.to_dict())
    for attr in ('surface_tiles','soil_tiles','heat_tiles','gas_tiles'):
        owner=getattr(w2,attr)
        setattr(w2,attr,dict(reversed(list(owner.items()))))
    original=stocks(w1)
    for _ in range(12):
        a=w1.advance(.06,trace_face_ledger=True)
        b=w2.advance(.06,trace_face_ledger=True)
        assert a==b
        assert w1.to_dict()==w2.to_dict()
    assert stocks(w1)==pytest.approx(original,rel=2e-12)
    assert any(w1.gas_tiles[k].total_moles('O2')>0 for k in gas if k!=(0,0))


def test_legacy_no_wind_snapshot_retains_unchanged_default_schema():
    base=make_world()
    old=ActiveRegionFieldWorld(
        base.world,base.surface_tiles,base.soil_tiles,
        base.heat_tiles,base.gas_tiles)
    checkpoint=old.to_dict()
    assert 'wind_faces' not in checkpoint
    assert ActiveRegionFieldWorld.from_dict(checkpoint).to_dict()==checkpoint
    assert 'wind_gas' not in old.advance(.1)['boundary']
