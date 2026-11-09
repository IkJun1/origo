"""T01/F04/W04: bounded wind-dependent 3D thermal mixing across real tiles.

The closure is explicitly symmetric thermal *exchange*, not resolved
compressible enthalpy advection. It preserves any spatially uniform Kelvin
field, paired Joules, 3D gas molecules and the shared World event clock.
"""
import math

import numpy as np
import pytest

from systema.active_region_runtime import ActiveRegionFieldWorld
from systema.disk_region_store import DiskBackedRegionWorld
from systema.ecohydrology import SoilWaterGrid
from systema.field_solvers import HeatField3D,IncompressibleMAC3D
from systema.fluids import SurfaceWater
from systema.gas_transport import GasSpeciesField3D
from systema.inter_region_wind import RegionalWindFace
from systema.inter_region_wind_heat import exchange_wind_heat_region_boundaries
from systema.region_residency import PagedRegionFieldWorld
from systema.world import World


def fixture(velocity=.4,uniform=False,mac=False):
    surface,soil,heat,gas={},{},{},{}
    for x in (0,1):
        k=(x,0)
        surface[k]=SurfaceWater.flat(2,2,dx=1.)
        soil[k]=SoilWaterGrid.uniform(
            (2,2),1.,infiltration_m_s=0.,hydraulic_diffusivity_m2_s=0.)
        t=np.full((2,2,2),285. if uniform else 300.)
        if not uniform:
            if x==0:
                t[-1,0,:]=320.
                t[-1,1,:]=290.
            else:
                t[0,0,:]=300.
                t[0,1,:]=310.
        density=1.2 if mac else 1.
        heat[k]=HeatField3D(
            t,np.full((2,2,2),density),
            np.full((2,2,2),1000.),np.full((2,2,2),1e-9),1.)
        gases=np.zeros((2,2,2))
        if x==0:
            gases[-1,0,:]=1.
        else:
            gases[0,1,:]=.7
        gas[k]=GasSpeciesField3D(
            (2,2,2),1.,0.,{'O2':gases,'CO2':np.full((2,2,2),.1)},
            flow=IncompressibleMAC3D((2,2,2),1.,1.2) if mac else None)
    faces=(RegionalWindFace(
        (0,0),(1,0),((velocity,velocity),(-velocity,-velocity))),)
    return ActiveRegionFieldWorld(
        World(752),surface,soil,heat,gas,wind_faces=faces)


def stocks(sim):
    return dict(
        heat=sum(h.energy_j for h in sim.heat_tiles.values()),
        O2=sum(g.total_moles('O2') for g in sim.gas_tiles.values()),
        CO2=sum(g.total_moles('CO2') for g in sim.gas_tiles.values()),
        water=sum(
            sim.surface_tiles[k].volume_m3+
            sim.soil_tiles[k].stored_water_m3+
            sim.soil_tiles[k].atmospheric_water_m3
            for k in sim.surface_tiles))


def assert_stocks(actual,base):
    for name in base:
        assert actual[name]==pytest.approx(base[name],rel=2e-12,abs=1e-8)


def test_coupled_world_directed_heat_transfer_matches_face_energy_equation():
    sim=fixture()
    initial=stocks(sim)
    a=sim.heat_tiles[(0,0)].temperature.copy()
    b=sim.heat_tiles[(1,0)].temperature.copy()
    out=sim.advance(.2,wind_heat_exchange=True,trace_face_ledger=True)
    expected=(.2*.4/1.)*(1.*1000.*1.**3)*(320.-300.)
    assert sim.heat_tiles[(0,0)].temperature[-1,0,0]==pytest.approx(
        a[-1,0,0]-expected/1000.)
    assert sim.heat_tiles[(1,0)].temperature[0,0,0]==pytest.approx(
        b[0,0,0]+expected/1000.)
    assert sim.heat_tiles[(0,0)].temperature[-1,1,0]==pytest.approx(291.6)
    assert sim.heat_tiles[(1,0)].temperature[0,1,0]==pytest.approx(308.4)
    assert out['boundary']['wind_heat']['energy_transferred_j']==pytest.approx(
        expected*4)
    assert out['boundary']['wind_heat']['active_face_cells']==4
    assert_stocks(stocks(sim),initial)
    e=[row for row in sim.world.log if row.get('domain')=='wind_heat_exchange']
    assert len(e)==2
    assert {tuple(v['source_region']) for v in e}=={(0,0),(1,0)}
    assert all(v['resource']=='sensible_heat' and v['unit']=='J' and
               v['derived_from']=='wind_speed_dependent_heat_exchange_closure'
               for v in e)
    assert sim.world.time==pytest.approx(.2)


def test_any_uniform_absolute_temperature_is_stationary_even_with_wind():
    sim=fixture(uniform=True)
    initial=sim.to_dict()
    out=sim.advance(.35,wind_heat_exchange=True)
    assert out['boundary']['wind_heat']['energy_transferred_j']==0.
    assert all(np.array_equal(h.temperature,np.full((2,2,2),285.))
               for h in sim.heat_tiles.values())
    assert_stocks(stocks(sim),stocks(
        ActiveRegionFieldWorld.from_dict(initial)))


def test_direct_wind_heat_model_is_atomic_with_real_owner_identity():
    sim=fixture()
    before=stocks(sim)
    owners={k:id(h) for k,h in sim.heat_tiles.items()}
    result=exchange_wind_heat_region_boundaries(
        sim.heat_tiles,sim.wind_faces,duration_s=.2,trace_faces=True,
        gas_grids=sim.gas_tiles)
    assert len(result['face_transfers'])==2
    assert {k:id(h) for k,h in sim.heat_tiles.items()}==owners
    assert_stocks(stocks(sim),before)


def test_nonuniform_capacity_rejected_without_any_world_partial_commit():
    sim=fixture()
    sim.heat_tiles[(0,0)].cp[0,0,0]=900.
    old=sim.to_dict()
    with pytest.raises(ValueError,match='uniform volumetric heat capacity'):
        sim.advance(.2,wind_heat_exchange=True,trace_face_ledger=True)
    assert sim.to_dict()==old


def test_local_mac_mass_density_mismatch_rejected():
    sim=fixture(mac=True)
    sim.heat_tiles[(0,0)].density[:]=1.
    sim.heat_tiles[(0,0)].cp[:]=1200.
    old=sim.to_dict()
    with pytest.raises(ValueError,match='mass density differs'):
        sim.advance(.1,wind_heat_exchange=True)
    assert sim.to_dict()==old


def test_invalid_switch_and_missing_wind_are_atomic():
    sim=fixture()
    old=sim.to_dict()
    for bad in (1,None,'true'):
        with pytest.raises(ValueError,match='switches'):
            sim.advance(.1,wind_heat_exchange=bad)
    unwound=ActiveRegionFieldWorld(
        sim.world,sim.surface_tiles,sim.soil_tiles,sim.heat_tiles,
        sim.gas_tiles)
    with pytest.raises(ValueError,match='requires registered wind'):
        unwound.advance(.1,wind_heat_exchange=True)
    assert sim.to_dict()==old


@pytest.mark.parametrize('bad',[math.inf,math.nan,-1.,True,'x'])
def test_invalid_step_duration_cannot_change_heat_or_gas(bad):
    sim=fixture()
    old=sim.to_dict()
    with pytest.raises(ValueError):
        exchange_wind_heat_region_boundaries(
            sim.heat_tiles,sim.wind_faces,duration_s=bad,
            gas_grids=sim.gas_tiles)
    assert sim.to_dict()==old


def test_wind_heat_cfl_can_refine_whole_world_without_ghost_events():
    sim=fixture(velocity=2.)
    before=sim.to_dict()
    with pytest.raises(ValueError,match='wind heat.*CFL'):
        sim.advance(.4,wind_heat_exchange=True,
                    adaptive_boundary=True,max_boundary_substeps=1,
                    trace_face_ledger=True)
    assert sim.to_dict()==before
    report=sim.advance(.4,wind_heat_exchange=True,
                       adaptive_boundary=True,trace_face_ledger=True)
    count=report['adaptive_boundary']['substeps']
    assert count==2
    assert report['adaptive_boundary']['integrated_absolute_flux'][
        'wind_sensible_heat_j']>0.
    manual=ActiveRegionFieldWorld.from_dict(before)
    manual.advance(.2,wind_heat_exchange=True,trace_face_ledger=True)
    manual.advance(.2,wind_heat_exchange=True,trace_face_ledger=True)
    assert sim.to_dict()==manual.to_dict()
    accepted=sum(
        len(row['wind_heat']['face_transfers'])
        for row in report['adaptive_boundary']['boundary_reports'])
    assert len([x for x in sim.world.log
                if x.get('domain')=='wind_heat_exchange'])==accepted


def test_cold_disk_regions_replay_with_molecular_and_thermal_transactions(tmp_path):
    reference=fixture()
    before=stocks(reference)
    pager=PagedRegionFieldWorld(
        ActiveRegionFieldWorld.from_dict(reference.to_dict()))
    pager.transition((0,0),'UNLOADED')
    disk=DiskBackedRegionWorld.create(tmp_path/'wind-heat',pager)
    for dt in (.11,.09,.17):
        actual=disk.advance(dt,wind_heat_exchange=True,
                            adaptive_boundary=True,trace_face_ledger=True)
        expected=reference.advance(dt,wind_heat_exchange=True,
                                   adaptive_boundary=True,trace_face_ledger=True)
        assert actual['adaptive_boundary']==expected['adaptive_boundary']
        assert disk.materialized_snapshot()==reference.to_dict()
        disk=DiskBackedRegionWorld.load(disk.root)
        assert disk.materialized_snapshot()==reference.to_dict()
    assert disk.world_time_s==pytest.approx(.37)
    assert_stocks(stocks(reference),before)


def test_wind_heat_is_registration_order_invariant_and_resumable():
    a=fixture()
    b=ActiveRegionFieldWorld.from_dict(a.to_dict())
    for field in ('surface_tiles','soil_tiles','heat_tiles','gas_tiles'):
        owner=getattr(b,field)
        setattr(b,field,dict(reversed(list(owner.items()))))
    for _ in range(5):
        x=a.advance(.12,wind_heat_exchange=True,trace_face_ledger=True)
        y=b.advance(.12,wind_heat_exchange=True,trace_face_ledger=True)
        assert x==y
        assert a.to_dict()==b.to_dict()
    assert a.to_dict()==ActiveRegionFieldWorld.from_dict(a.to_dict()).to_dict()
