"""W04: directional real face-transfer journal, SI units and replay."""
import math

import numpy as np
import pytest

from systema.w_world.active_region_fields import exchange_active_region_fields
from systema.w_world.active_region_runtime import ActiveRegionFieldWorld
from systema.w_world.disk_region_store import DiskBackedRegionWorld
from systema.g_ecology.ecohydrology import SoilWaterGrid
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.fluids import SurfaceWater
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.w_world.region_residency import PagedRegionFieldWorld
from systema.w_world.world import World


def fixture():
    depths={(0,0):1.,(1,0):.08,(0,1):.35,(1,1):.65}
    soil_water={(0,0):.8,(1,0):.1,(0,1):.55,(1,1):.2}
    thermal={(0,0):330.,(1,0):280.,(0,1):300.,(1,1):310.}
    oxygen={(0,0):.9,(1,0):.1,(0,1):.5,(1,1):.3}
    carbon={(0,0):.1,(1,0):.7,(0,1):.45,(1,1):.2}
    surf,soil,heat,gas={},{},{},{}
    for k in sorted(depths):
        shape=(2,2,2)
        v=lambda n:np.full(shape,n)
        surf[k]=SurfaceWater(
            np.full((2,2),depths[k]),np.zeros((2,2)),1.,.38)
        soil[k]=SoilWaterGrid(
            np.full((2,2),soil_water[k]),np.ones((2,2)),
            infiltration_m_s=0.,hydraulic_diffusivity_m2_s=.1)
        heat[k]=HeatField3D(v(thermal[k]),v(1.),v(2.),v(.5),1.)
        gas[k]=GasSpeciesField3D(
            shape,1.,.1,{'O2':v(oxygen[k]),'CO2':v(carbon[k])})
    return ActiveRegionFieldWorld(World(184),surf,soil,heat,gas)


def inventory(sim):
    return dict(
        water=math.fsum(sim.surface_tiles[k].volume_m3+
                        sim.soil_tiles[k].stored_water_m3 for k in sim.surface_tiles),
        energy=math.fsum(t.energy_j for t in sim.heat_tiles.values()),
        gas={name:math.fsum(g.total_moles(name)
                           for g in sim.gas_tiles.values())
             for name in ('O2','CO2')})


def assert_inventory_equal(actual,expected):
    assert actual['water']==pytest.approx(expected['water'],rel=2e-12)
    assert actual['energy']==pytest.approx(expected['energy'],rel=2e-12)
    for species in ('O2','CO2'):
        assert actual['gas'][species]==pytest.approx(expected['gas'][species],
                                                    rel=2e-12)


def journal(sim):
    return [e for e in sim.world.log
            if e.get('type')=='regional_flux_transfer']


def test_opt_in_directional_solver_faces_equal_real_volume_energy_and_moles():
    sim=fixture()
    s0=inventory(sim)
    result=exchange_active_region_fields(
        sim.surface_tiles,sim.soil_tiles,sim.heat_tiles,
        gas_grids=sim.gas_tiles,duration_s=.05,trace_faces=True)
    assert_inventory_equal(inventory(sim),s0)
    for domain,key,total in (
        (result['water']['surface'],'m3',
         result['water']['surface']['transferred_m3']),
        (result['water']['soil'],'m3',
         result['water']['soil']['transferred_m3']),
        (result['heat'],'J',result['heat']['energy_transferred_j'])):
        records=domain['face_transfers']
        assert records
        assert math.fsum(x['quantity'] for x in records)==pytest.approx(total)
        for e in records:
            assert e['unit']==key and e['quantity']>0
            a,b=e['source_region'],e['target_region']
            assert sum(abs(a[i]-b[i]) for i in (0,1))==1
    assert sum(r['quantity'] for r in result['gas']['face_transfers']
               if r['species']=='O2')==pytest.approx(
        result['gas']['transported_moles']['O2'])
    assert sum(r['quantity'] for r in result['gas']['face_transfers']
               if r['species']=='CO2')==pytest.approx(
        result['gas']['transported_moles']['CO2'])


def test_optional_face_tracing_does_not_change_physical_solvers():
    sim=fixture()
    reference=ActiveRegionFieldWorld.from_dict(sim.to_dict())
    no_trace=exchange_active_region_fields(
        sim.surface_tiles,sim.soil_tiles,sim.heat_tiles,
        gas_grids=sim.gas_tiles,duration_s=.05)
    yes_trace=exchange_active_region_fields(
        reference.surface_tiles,reference.soil_tiles,reference.heat_tiles,
        gas_grids=reference.gas_tiles,duration_s=.05,trace_faces=True)
    assert sim.to_dict()==reference.to_dict()
    assert 'face_transfers' not in no_trace['water']['surface']
    assert 'face_transfers' not in no_trace['gas']
    assert 'face_transfers' in yes_trace['water']['surface']


def test_world_log_tracks_real_flux_source_target_species_and_time_bracket():
    sim=fixture()
    before=inventory(sim)
    report=sim.advance(.5,adaptive_boundary=True,trace_face_ledger=True)
    assert report['adaptive_boundary']['substeps']>=2
    events=journal(sim)
    assert events
    assert all(e['type']=='regional_flux_transfer' and
               e['derived_from']=='authoritative_conservative_face_solver' and
               e['time_precision']=='world_substep_bracket' and
               0<=e['observed_interval_start_s']<
               e['observed_interval_end_s']<=.5+1e-12 and
               e['quantity']>0 for e in events)
    assert {'surface_water','soil_water','sensible_heat','gas_species'} <= {
        e['domain'] for e in events}
    for i,one in enumerate(report['adaptive_boundary']['boundary_reports']):
        begin=i*.5/report['adaptive_boundary']['substeps']
        end=(i+1)*.5/report['adaptive_boundary']['substeps']
        actual=[e for e in events
                if abs(e['observed_interval_start_s']-begin)<1e-10]
        expected=(len(one['water']['surface']['face_transfers'])+
                  len(one['water']['soil']['face_transfers'])+
                  len(one['heat']['face_transfers'])+
                  len(one['gas']['face_transfers']))
        assert len(actual)==expected
        assert all(e['observed_interval_end_s']==pytest.approx(end) for e in actual)
    assert_inventory_equal(inventory(sim),before)
    snap=sim.to_dict()
    assert ActiveRegionFieldWorld.from_dict(snap).to_dict()==snap
    next_step=ActiveRegionFieldWorld.from_dict(snap)
    sim.advance(.05,trace_face_ledger=True)
    next_step.advance(.05,trace_face_ledger=True)
    assert sim.to_dict()==next_step.to_dict()


def test_failed_adaptive_attempt_does_not_leave_phantom_flux_events():
    sim=fixture()
    snap=sim.to_dict()
    with pytest.raises(ValueError,match='CFL'):
        sim.advance(.5,adaptive_boundary=True,
                    max_boundary_substeps=1,trace_face_ledger=True)
    assert sim.to_dict()==snap
    assert journal(sim)==[]


def test_invalid_trace_flag_and_face_metadata_are_fail_closed():
    sim=fixture()
    before=sim.to_dict()
    for bad in (1,None,'yes'):
        with pytest.raises(ValueError,match='switches'):
            sim.advance(.05,trace_face_ledger=bad)
    assert sim.to_dict()==before


def test_paged_and_disk_region_flux_journal_replay_identically(tmp_path):
    reference=fixture()
    pager=PagedRegionFieldWorld(
        ActiveRegionFieldWorld.from_dict(reference.to_dict()))
    pager.transition((1,0),'UNLOADED')
    pager.transition((1,1),'DORMANT')
    disk=DiskBackedRegionWorld.create(tmp_path/'face-journal',pager)
    full=reference.advance(.5,adaptive_boundary=True,trace_face_ledger=True)
    dr=disk.advance(.5,adaptive_boundary=True,trace_face_ledger=True)
    assert full['adaptive_boundary']==dr['adaptive_boundary']
    assert disk.materialized_snapshot()==reference.to_dict()
    loaded=DiskBackedRegionWorld.load(disk.root)
    assert loaded.materialized_snapshot()==reference.to_dict()
    assert len(journal(reference))>0
    assert loaded.world_time_s==pytest.approx(.5)



def test_forged_face_direction_cannot_pass_per_region_stock_change_audit(monkeypatch):
    import systema.w_world.active_region_fields as engine
    sim=fixture()
    unchanged=sim.to_dict()
    original=engine.exchange_heat_region_boundaries
    def reverse_one_heat_face(*args,**kwargs):
        report=original(*args,**kwargs)
        record=report['face_transfers'][0]
        record['source_region'],record['target_region']=(
            record['target_region'],record['source_region'])
        return report
    monkeypatch.setattr(engine,'exchange_heat_region_boundaries',
                        reverse_one_heat_face)
    with pytest.raises(ArithmeticError,match='stock-change audit'):
        exchange_active_region_fields(
            sim.surface_tiles,sim.soil_tiles,sim.heat_tiles,
            gas_grids=sim.gas_tiles,duration_s=.05,trace_faces=True)
    assert sim.to_dict()==unchanged
