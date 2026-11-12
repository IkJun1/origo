"""T01: radiative patch links exchange real thermal energy, no shadow ledgers."""
from __future__ import annotations

import copy
import math

import numpy as np
import pytest

from systema.w_world.active_region_runtime import ActiveRegionFieldWorld
from systema.w_world.disk_region_store import DiskBackedRegionWorld
from systema.g_ecology.ecohydrology import SoilWaterGrid
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.fluids import SurfaceWater
from systema.t_thermal.radiative_heat import (
    RadiativePatchLink,STEFAN_BOLTZMANN_W_M2_K4,
    exchange_radiative_patch_heat)
from systema.w_world.region_residency import PagedRegionFieldWorld
from systema.w_world.world import World


def link(*,emissivity_a=.8,emissivity_b=.6,view_factor=.75):
    return RadiativePatchLink((0,0),(1,0,0),(1,0),(0,0,0),
                              area_m2=.6,view_factor=view_factor,
                              emissivity_a=emissivity_a,
                              emissivity_b=emissivity_b)


def world(*,cp=1000.,temp_a=350.,temp_b=280.,links=None):
    s={};soil={};h={}
    for key,hot in (((0,0),temp_a),((1,0),temp_b)):
        s[key]=SurfaceWater.flat(2,2,dx=1.)
        soil[key]=SoilWaterGrid.uniform(
            (2,2),1.,infiltration_m_s=0.,
            hydraulic_diffusivity_m2_s=0.)
        initial=np.full((2,2,2),300.)
        cell=(1,0,0) if key==(0,0) else (0,0,0)
        initial[cell]=hot
        h[key]=HeatField3D(initial,np.ones((2,2,2)),
                            np.full((2,2,2),cp),
                            np.full((2,2,2),1e-9),1.)
    return ActiveRegionFieldWorld(
        World(948),s,soil,h,radiative_links=(link(),) if links is None else links)


def stocks(w):
    return sum(tile.energy_j for tile in w.heat_tiles.values())


def test_stefan_boltzmann_flux_uses_real_cell_energy_without_other_sources():
    w=world()
    before=stocks(w)
    original=(float(w.heat_tiles[(0,0)].temperature[1,0,0]),
              float(w.heat_tiles[(1,0)].temperature[0,0,0]))
    d=link()
    resistance=1/d.emissivity_a+1/d.emissivity_b-2+1/d.view_factor
    expected=(STEFAN_BOLTZMANN_W_M2_K4*d.area_m2*
              (original[0]**4-original[1]**4)/resistance*.1)
    report=exchange_radiative_patch_heat(
        w.heat_tiles,w.radiative_links,duration_s=.1,trace_faces=True)
    assert report['energy_transferred_j']==pytest.approx(expected)
    assert w.heat_tiles[(0,0)].temperature[1,0,0]==pytest.approx(
        original[0]-expected/1000.)
    assert w.heat_tiles[(1,0)].temperature[0,0,0]==pytest.approx(
        original[1]+expected/1000.)
    row=report['face_transfers'][0]
    assert row['source_region']==[0,0] and row['target_region']==[1,0]
    assert row['source_cell']==[1,0,0] and row['target_cell']==[0,0,0]
    assert row['quantity']==pytest.approx(expected)
    assert stocks(w)==pytest.approx(before,rel=2e-12)


def test_emissivity_and_view_factor_reduce_flux_and_equal_temperatures_do_nothing():
    full=world(links=(link(emissivity_a=1.,emissivity_b=1.,view_factor=1.),))
    dimmed=world()
    a=exchange_radiative_patch_heat(full.heat_tiles,full.radiative_links,
                                    duration_s=.1)
    b=exchange_radiative_patch_heat(dimmed.heat_tiles,dimmed.radiative_links,
                                    duration_s=.1)
    assert 0<b['energy_transferred_j']<a['energy_transferred_j']
    equal=world(temp_a=300.,temp_b=300.)
    state=equal.to_dict()
    result=equal.advance(.1,radiative_heat_exchange=True,trace_face_ledger=True)
    assert result['boundary']['radiative_heat']['energy_transferred_j']==0.
    assert equal.heat_tiles[(0,0)].temperature[1,0,0]==300.
    assert equal.heat_tiles[(1,0)].temperature[0,0,0]==300.
    assert not any(e.get('type')=='radiative_heat_transfer'
                   for e in equal.world.log)


def test_bad_registration_and_duplicate_reversed_pair_cannot_create_heat():
    real=world()
    before=real.to_dict()
    with pytest.raises(ValueError,match='duplicate'):
        ActiveRegionFieldWorld(
            real.world,real.surface_tiles,real.soil_tiles,real.heat_tiles,
            radiative_links=(link(),link()))
    d=link()
    reverse=RadiativePatchLink(d.region_b,d.cell_b,d.region_a,d.cell_a,
                d.area_m2,d.view_factor,d.emissivity_b,d.emissivity_a)
    with pytest.raises(ValueError,match='duplicate'):
        ActiveRegionFieldWorld(
            real.world,real.surface_tiles,real.soil_tiles,real.heat_tiles,
            radiative_links=(d,reverse))
    assert real.to_dict()==before


@pytest.mark.parametrize('invalid',[-.1,0.,math.nan,math.inf,True])
def test_invalid_link_area_or_emissivity_is_rejected(invalid):
    data=link().to_dict()
    data['area_m2']=invalid
    with pytest.raises(ValueError):
        RadiativePatchLink.from_dict(data)
    data=link().to_dict()
    data['emissivity_a']=invalid
    with pytest.raises(ValueError):
        RadiativePatchLink.from_dict(data)


def test_missing_cell_or_owner_and_wrong_switch_rollback():
    bad=RadiativePatchLink((0,0),(30,0,0),(1,0),(0,0,0),.6)
    sim=world(links=(bad,))
    snapshot=sim.to_dict()
    with pytest.raises(ValueError,match='outside'):
        sim.advance(.1,radiative_heat_exchange=True)
    assert sim.to_dict()==snapshot
    sim=world()
    before=sim.to_dict()
    with pytest.raises(ValueError,match='switches'):
        sim.advance(.1,radiative_heat_exchange=1)
    assert sim.to_dict()==before
    with pytest.raises(ValueError,match='registered patch'):
        world(links=()).advance(.1,radiative_heat_exchange=True)
    assert sim.to_dict()==before


def test_explicit_radiation_cfl_fails_closed_and_adaptive_retry_matches_manual():
    faces=(link(emissivity_a=1.,emissivity_b=1.,view_factor=1.),)
    w=world(cp=1.,links=faces)
    initial=w.to_dict()
    with pytest.raises(ValueError,match='radiation explicit CFL'):
        w.advance(.5,radiative_heat_exchange=True,trace_face_ledger=True)
    assert w.to_dict()==initial
    out=w.advance(.5,radiative_heat_exchange=True,
                  adaptive_boundary=True,trace_face_ledger=True)
    count=out['adaptive_boundary']['substeps']
    assert count>1
    assert out['adaptive_boundary']['integrated_absolute_flux'][
        'radiative_sensible_heat_j']>0.
    manual=ActiveRegionFieldWorld.from_dict(initial)
    for _ in range(count):
        manual.advance(.5/count,radiative_heat_exchange=True,
                       trace_face_ledger=True)
    assert w.to_dict()==manual.to_dict()


def test_real_world_time_journal_and_snapshot_replay():
    w=world()
    original=stocks(w)
    response=w.advance(.1,radiative_heat_exchange=True,trace_face_ledger=True)
    rows=[e for e in w.world.log if e.get('type')=='radiative_heat_transfer']
    assert len(rows)==1
    row=rows[0]
    assert row['source_region']==[0,0] and row['source_cell']==[1,0,0]
    assert row['target_region']==[1,0] and row['target_cell']==[0,0,0]
    assert row['observed_interval_start_s']==0.
    assert row['observed_interval_end_s']==pytest.approx(.1)
    assert row['quantity']==pytest.approx(
        response['boundary']['radiative_heat']['energy_transferred_j'])
    assert stocks(w)==pytest.approx(original,rel=2e-12)
    checkpoint=w.to_dict()
    reloaded=ActiveRegionFieldWorld.from_dict(checkpoint)
    assert reloaded.to_dict()==checkpoint
    for _ in range(3):
        a=w.advance(.075,radiative_heat_exchange=True,trace_face_ledger=True)
        b=reloaded.advance(.075,radiative_heat_exchange=True,trace_face_ledger=True)
        assert a==b and w.to_dict()==reloaded.to_dict()


def test_disk_unloaded_tile_matches_full_radiation_replay(tmp_path):
    full=world()
    before=stocks(full)
    paged=PagedRegionFieldWorld(
        ActiveRegionFieldWorld.from_dict(full.to_dict()))
    paged.transition((1,0),'UNLOADED')
    disk=DiskBackedRegionWorld.create(tmp_path/'radiation',paged)
    for dt in (.1,.15,.05):
        a=full.advance(dt,radiative_heat_exchange=True,trace_face_ledger=True)
        b=disk.advance(dt,radiative_heat_exchange=True,trace_face_ledger=True)
        assert a['boundary']==b['boundary']
        assert disk.materialized_snapshot()==full.to_dict()
        disk=DiskBackedRegionWorld.load(disk.root)
        assert disk.materialized_snapshot()==full.to_dict()
    assert stocks(full)==pytest.approx(before,rel=2e-12)
    with pytest.raises(ValueError,match='zero-face culling'):
        disk.advance(.1,cull_zero_flux=True,radiative_heat_exchange=True)


def test_link_zero_duration_is_identity_and_serialization_preserves_parameters():
    w=world()
    before=w.to_dict()
    assert RadiativePatchLink.from_dict(link().to_dict())==link()
    r=exchange_radiative_patch_heat(
        w.heat_tiles,w.radiative_links,duration_s=0.,trace_faces=True)
    assert r['energy_transferred_j']==0.
    assert r['face_transfers']==[]
    assert w.to_dict()==before
