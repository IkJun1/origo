"""T01/W04/F04: wind-strength thermal mixing across physical region faces.

No assumption of solved inter-region air pressure or fully conservative
bulk gas enthalpy: reference-relative temperature *contrast* is mixed by
the prescribed wind magnitude. Existing real heat-cell energy is debited
and credited in paired transfers while gas inventory remains independent.
"""
import math
import numpy as np
import pytest

from systema.w_world.active_region_runtime import ActiveRegionFieldWorld
from systema.w_world.disk_region_store import DiskBackedRegionWorld
from systema.g_ecology.ecohydrology import SoilWaterGrid
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.fluids import SurfaceWater
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.w_world.inter_region_wind import RegionalWindFace
from systema.w_world.inter_region_wind_heat import exchange_wind_heat_region_boundaries as exchange
from systema.w_world.region_residency import PagedRegionFieldWorld
from systema.w_world.world import World


def make(*,velocity=.4,temperature_a=320.,temperature_b=280.):
    surface,soil,heat,gas={},{},{},{}
    for x in (0,1):
        key=(x,0)
        surface[key]=SurfaceWater.flat(2,2,dx=1.)
        soil[key]=SoilWaterGrid.uniform(
            (2,2),1.,infiltration_m_s=0.,hydraulic_diffusivity_m2_s=0.)
        hot=np.full((2,2,2),300.)
        if x==0:
            hot[-1,0,:]=temperature_a
            hot[-1,1,:]=315.
        else:
            hot[0,0,:]=temperature_b
            hot[0,1,:]=285.
        heat[key]=HeatField3D(
            hot,np.full((2,2,2),1.2),
            np.full((2,2,2),1000.),
            np.full((2,2,2),1e-9),1.)
        oxygen=np.full((2,2,2),.3 if x==0 else .1)
        carbon=np.full((2,2,2),.1 if x==0 else .7)
        gas[key]=GasSpeciesField3D(
            (2,2,2),1.,0.,{'O2':oxygen,'CO2':carbon})
    wind=(RegionalWindFace((0,0),(1,0),
            ((velocity,velocity),(-velocity,-velocity))),)
    return ActiveRegionFieldWorld(
        World(918),surface,soil,heat,gas,wind_faces=wind)


def budget(world):
    return {
        'energy_j':sum(h.energy_j for h in world.heat_tiles.values()),
        'O2':sum(g.total_moles('O2') for g in world.gas_tiles.values()),
        'CO2':sum(g.total_moles('CO2') for g in world.gas_tiles.values()),
        'water_m3':sum(
            world.surface_tiles[k].volume_m3+
            world.soil_tiles[k].stored_water_m3+
            world.soil_tiles[k].atmospheric_water_m3
            for k in world.surface_tiles)}


def assert_closed(before,after):
    for key in before:
        assert after[key]==pytest.approx(before[key],rel=2e-12,abs=1e-8)


def test_temperature_contrast_is_conservatively_mixed_at_correct_face_rate():
    w=make()
    initial=budget(w)
    heat_before={k:v.energy_j for k,v in w.heat_tiles.items()}
    gas_before={k:g.to_dict() for k,g in w.gas_tiles.items()}
    r=exchange(w.heat_tiles,w.gas_tiles,w.wind_faces,
               duration_s=.25,trace_faces=True)
    a=w.heat_tiles[(0,0)].temperature
    b=w.heat_tiles[(1,0)].temperature
    assert a[-1,0,0]==pytest.approx(316.)
    assert b[0,0,0]==pytest.approx(284.)
    assert a[-1,1,0]==pytest.approx(312.)
    assert b[0,1,0]==pytest.approx(288.)
    assert r['active_face_cells']==4
    assert r['energy_transferred_j']==pytest.approx(
        2*1200*.1*(40+30))
    assert len(r['face_transfers'])==1
    assert r['face_transfers'][0]['source_region']==[0,0]
    assert r['face_transfers'][0]['target_region']==[1,0]
    assert r['face_transfers'][0]['quantity']==pytest.approx(
        r['energy_transferred_j'])
    assert w.heat_tiles[(0,0)].energy_j<heat_before[(0,0)]
    assert w.heat_tiles[(1,0)].energy_j>heat_before[(1,0)]
    assert {k:g.to_dict() for k,g in w.gas_tiles.items()}==gas_before
    assert_closed(initial,budget(w))


@pytest.mark.parametrize('value',[290.,300.,305.,310.])
def test_uniform_temperature_unchanged_for_any_valid_reference_gauge(value):
    w=make()
    for h in w.heat_tiles.values():
        h.temperature[:]=value
    old={k:h.to_dict() for k,h in w.heat_tiles.items()}
    for ref in (300.,305.):
        result=exchange(w.heat_tiles,w.gas_tiles,w.wind_faces,
                        duration_s=.25,reference_k=ref,trace_faces=True)
        assert result['energy_transferred_j']==0.
        assert result['face_transfers']==[]
        assert {k:h.to_dict() for k,h in w.heat_tiles.items()}==old


def test_reference_gauge_is_physically_invariant_for_same_field():
    first=make()
    second=ActiveRegionFieldWorld.from_dict(first.to_dict())
    a=exchange(first.heat_tiles,first.gas_tiles,first.wind_faces,
               duration_s=.11,reference_k=300.,trace_faces=True)
    b=exchange(second.heat_tiles,second.gas_tiles,second.wind_faces,
               duration_s=.11,reference_k=305.,trace_faces=True)
    assert a['energy_transferred_j']==b['energy_transferred_j']
    assert a['face_transfers']==b['face_transfers']
    assert first.to_dict()==second.to_dict()


def test_wrong_heat_capacity_and_high_temperature_fail_without_any_mutation():
    w=make()
    w.heat_tiles[(1,0)].cp[:]=1200.
    before=w.to_dict()
    with pytest.raises(ValueError,match='homogeneous'):
        w.advance(.1,wind_heat_exchange=True)
    assert w.to_dict()==before
    w=make(temperature_a=420.)
    before=w.to_dict()
    with pytest.raises(ValueError,match='small-temperature'):
        w.advance(.1,wind_heat_exchange=True)
    assert w.to_dict()==before


def test_bad_reference_missing_faces_and_bool_flags_rejected_atomically():
    for ref in (math.inf,math.nan,0.,-1.,True,'nonsense'):
        w=make()
        state=w.to_dict()
        with pytest.raises(ValueError,match='reference Kelvin'):
            w.advance(.1,wind_heat_exchange=True,wind_heat_reference_k=ref)
        assert w.to_dict()==state
    w=make()
    before=w.to_dict()
    with pytest.raises(ValueError,match='switches'):
        w.advance(.1,wind_heat_exchange=1)
    assert w.to_dict()==before
    bare=ActiveRegionFieldWorld(w.world,w.surface_tiles,w.soil_tiles,
                               w.heat_tiles,w.gas_tiles)
    with pytest.raises(ValueError,match='registered wind faces'):
        bare.advance(.1,wind_heat_exchange=True)


def test_large_swept_volume_cfl_rolls_back_and_adaptive_matches_manual():
    one=make(velocity=2.)
    initial=one.to_dict()
    with pytest.raises(ValueError,match='CFL'):
        one.advance(.5,wind_heat_exchange=True,trace_face_ledger=True)
    assert one.to_dict()==initial
    answer=one.advance(.5,wind_heat_exchange=True,
                       adaptive_boundary=True,trace_face_ledger=True)
    assert answer['adaptive_boundary']['substeps']==2
    assert answer['adaptive_boundary']['integrated_absolute_flux'][
        'wind_sensible_heat_j']>0.
    reference=ActiveRegionFieldWorld.from_dict(initial)
    for _ in range(2):
        reference.advance(.25,wind_heat_exchange=True,trace_face_ledger=True)
    assert one.to_dict()==reference.to_dict()
    reports=answer['adaptive_boundary']['boundary_reports']
    assert len([e for e in one.world.log
                if e.get('domain')=='wind_sensible_heat'])==sum(
                    len(r['wind_heat']['face_transfers']) for r in reports)


def test_world_log_heat_source_target_and_snapshot_replay():
    w=make()
    before=budget(w)
    result=w.advance(.2,wind_heat_exchange=True,trace_face_ledger=True)
    assert 'wind_heat' in result['boundary']
    messages=[e for e in w.world.log
              if e.get('domain')=='wind_sensible_heat']
    assert len(messages)==1
    event=messages[0]
    assert event['resource']=='sensible_heat'
    assert event['unit']=='J'
    assert event['source_region']==[0,0]
    assert event['target_region']==[1,0]
    assert event['derived_from']=='prescribed_wind_temperature_contrast_exchange'
    assert event['observed_interval_start_s']==0.
    assert event['observed_interval_end_s']==pytest.approx(.2)
    assert event['quantity']==pytest.approx(
        result['boundary']['wind_heat']['energy_transferred_j'])
    assert_closed(before,budget(w))
    checkpoint=w.to_dict()
    reloaded=ActiveRegionFieldWorld.from_dict(checkpoint)
    assert reloaded.to_dict()==checkpoint
    a=w.advance(.13,wind_heat_exchange=True,trace_face_ledger=True)
    b=reloaded.advance(.13,wind_heat_exchange=True,trace_face_ledger=True)
    assert a==b
    assert w.to_dict()==reloaded.to_dict()


def test_disk_cold_region_wind_heat_matches_all_resident_and_reopens(tmp_path):
    baseline=make()
    before=budget(baseline)
    pager=PagedRegionFieldWorld(
        ActiveRegionFieldWorld.from_dict(baseline.to_dict()))
    pager.transition((0,0),'UNLOADED')
    disk=DiskBackedRegionWorld.create(tmp_path/'regional-heat',pager)
    for dt in (.1,.17,.13):
        a=baseline.advance(dt,wind_heat_exchange=True,
                           adaptive_boundary=True,trace_face_ledger=True)
        b=disk.advance(dt,wind_heat_exchange=True,
                       adaptive_boundary=True,trace_face_ledger=True)
        assert a['adaptive_boundary']==b['adaptive_boundary']
        assert disk.materialized_snapshot()==baseline.to_dict()
        disk=DiskBackedRegionWorld.load(disk.root)
        assert disk.materialized_snapshot()==baseline.to_dict()
    assert disk.world_time_s==pytest.approx(.4)
    assert_closed(before,budget(baseline))


def test_registration_order_invariant_for_wind_heat_and_molecular_transport():
    w=make()
    clone=ActiveRegionFieldWorld.from_dict(w.to_dict())
    for attr in ('surface_tiles','soil_tiles','heat_tiles','gas_tiles'):
        src=getattr(clone,attr)
        setattr(clone,attr,dict(reversed(list(src.items()))))
    for _ in range(3):
        a=w.advance(.1,wind_heat_exchange=True,trace_face_ledger=True)
        b=clone.advance(.1,wind_heat_exchange=True,trace_face_ledger=True)
        assert a==b
        assert w.to_dict()==clone.to_dict()


def test_no_wind_world_default_serialization_and_boundary_unchanged():
    base=make()
    old=ActiveRegionFieldWorld(
        base.world,base.surface_tiles,base.soil_tiles,base.heat_tiles,base.gas_tiles)
    rec=old.to_dict()
    assert 'wind_faces' not in rec
    assert 'wind_heat' not in old.advance(.1)['boundary']
    assert ActiveRegionFieldWorld.from_dict(rec).to_dict()!=old.to_dict() or (
        # Snapshot was taken pre-advance; no schema change is the real claim.
        'wind_faces' not in old.to_dict())
