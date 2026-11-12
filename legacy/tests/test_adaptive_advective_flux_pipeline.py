"""End-to-end W02/W03/W04/F03/F04/T01 integrated CPU physics pipeline.

A spatially varying real gas velocity field, boundary water/heat/gas
transfers, Strang local physics, adaptive CFL, causal World face events
and cold on-disk region all share one exact CPU World clock.
"""
import math

import numpy as np
import pytest

from systema.w_world.active_region_runtime import ActiveRegionFieldWorld
from systema.w_world.disk_region_store import DiskBackedRegionWorld
from systema.g_ecology.ecohydrology import SoilWaterGrid
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.mac_fluid import IncompressibleMAC3D
from systema.f_fluids.fluids import SurfaceWater
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.w_world.region_residency import PagedRegionFieldWorld
from systema.w_world.world import World


def make_flow():
    flow=IncompressibleMAC3D((2,2,2),dx=1.,density=1.2)
    psi=np.zeros((3,3))
    psi[1,1]=.2
    for z in (0,1):
        for x in range(3):
            for y in range(2):
                flow.u[x,y,z]=psi[x,y+1]-psi[x,y]
        for x in range(2):
            for y in range(3):
                flow.v[x,y,z]=-(psi[x+1,y]-psi[x,y])
    assert flow.max_divergence<1e-12
    return flow


def world():
    s,w,h,g={},{},{},{}
    for x in (0,1):
        key=(x,0)
        value=1. if x==0 else .04
        s[key]=SurfaceWater(
            np.full((2,2),value),np.zeros((2,2)),1.,.38)
        w[key]=SoilWaterGrid(
            np.full((2,2),.6 if x==0 else .2),
            np.ones((2,2)),infiltration_m_s=.002,
            hydraulic_diffusivity_m2_s=.1)
        make=lambda n:np.full((2,2,2),n)
        h[key]=HeatField3D(
            make(330. if x==0 else 280.),
            make(1.),make(2.),make(.5),1.)
        oxygen=make(.5 if x==0 else .1)
        if x==0:
            oxygen[0,0,0]=1.
        g[key]=GasSpeciesField3D(
            (2,2,2),1.,.08,{'O2':oxygen,
                           'CO2':make(.2 if x==0 else .4)},
            flow=make_flow() if x==0 else None)
    return ActiveRegionFieldWorld(World(483),s,w,h,g)


def totals(reference):
    return dict(
        water=sum(reference.surface_tiles[k].volume_m3+
                  reference.soil_tiles[k].stored_water_m3+
                  reference.soil_tiles[k].atmospheric_water_m3
                  for k in reference.surface_tiles),
        energy=sum(g.energy_j for g in reference.heat_tiles.values()),
        O2=sum(g.total_moles('O2') for g in reference.gas_tiles.values()),
        CO2=sum(g.total_moles('CO2') for g in reference.gas_tiles.values()))


def test_full_multiphysics_3d_flow_flux_journal_and_disk_clock(tmp_path):
    reference=world()
    initial=totals(reference)
    page=PagedRegionFieldWorld(
        ActiveRegionFieldWorld.from_dict(reference.to_dict()))
    page.transition((0,0),'UNLOADED')
    disk=DiskBackedRegionWorld.create(tmp_path/'integrated-a',page)
    original=disk.materialized_snapshot()
    original_manifest=disk.manifest_path.read_bytes()

    with pytest.raises(ValueError,match='CFL'):
        disk.advance(.5,local_transport=True,adaptive_boundary=True,
                     max_boundary_substeps=1,trace_face_ledger=True)
    assert disk.manifest_path.read_bytes()==original_manifest
    assert disk.materialized_snapshot()==original

    result=disk.advance(
        .5,local_transport=True,adaptive_boundary=True,
        trace_face_ledger=True)
    expected=reference.advance(
        .5,local_transport=True,adaptive_boundary=True,
        trace_face_ledger=True)
    assert result['adaptive_boundary']==expected['adaptive_boundary']
    assert result['adaptive_boundary']['substeps']>=2
    assert result['local_half_steps'][0]['gas_mac_flow_regions']==1
    assert disk.materialized_snapshot()==reference.to_dict()
    assert disk.world_time_s==pytest.approx(.5)

    events=[e for e in reference.world.log
            if e.get('type')=='regional_flux_transfer']
    assert events
    # Only accepted CFL substeps may contribute persistent face events.
    accepted_count=sum(
        len(b['water']['surface']['face_transfers'])+
        len(b['water']['soil']['face_transfers'])+
        len(b['heat']['face_transfers'])+
        len(b['gas']['face_transfers'])
        for b in expected['adaptive_boundary']['boundary_reports'])
    assert len(events)==accepted_count

    assert {'surface_water','soil_water','sensible_heat','gas_species'} <= {
        e['domain'] for e in events}
    for name,start in initial.items():
        assert totals(reference)[name]==pytest.approx(start,rel=3e-12)
    assert disk.region_modes[(0,0)]=='UNLOADED'
    assert disk.read_region((0,0))['fields']['gas']['flow'] is not None

    restored=DiskBackedRegionWorld.load(disk.root)
    restored_snapshot=restored.materialized_snapshot()
    baseline=reference.to_dict()
    if restored_snapshot!=baseline:
        for top in baseline:
            if restored_snapshot[top]!=baseline[top]:
                if isinstance(baseline[top],dict):
                    for section in baseline[top]:
                        if restored_snapshot[top].get(section)!=baseline[top][section]:
                            if section=='log':
                                a=restored_snapshot[top][section]
                                b=baseline[top][section]
                                difference=next(
                                    (i for i,(x,y) in enumerate(zip(a,b)) if x!=y),
                                    None)
                                raise AssertionError(
                                    f'reloaded World.log mismatch: lengths {len(a)}/{len(b)}, '
                                    f'first index {difference}, '
                                    f'actual {a[difference] if difference is not None else None}, '
                                    f'expected {b[difference] if difference is not None else None}')
                            raise AssertionError(
                                f'reloaded World.{section} mismatch: '
                                f'actual {str(restored_snapshot[top][section])[:1000]}, '
                                f'expected {str(baseline[top][section])[:1000]}')
                raise AssertionError(f'reloaded {top} mismatch')
    result2=restored.advance(
        .1,local_transport=True,adaptive_boundary=True,
        trace_face_ledger=True)
    expected2=reference.advance(
        .1,local_transport=True,adaptive_boundary=True,
        trace_face_ledger=True)
    assert result2['adaptive_boundary']==expected2['adaptive_boundary']
    assert restored.materialized_snapshot()==reference.to_dict()
    assert restored.world_time_s==pytest.approx(.6)
    for name,start in initial.items():
        assert totals(reference)[name]==pytest.approx(start,rel=3e-12)


def test_combined_pipeline_replay_unchanged_when_tile_order_is_reversed():
    a=world()
    b=ActiveRegionFieldWorld.from_dict(a.to_dict())
    for attr in ('surface_tiles','soil_tiles','heat_tiles','gas_tiles'):
        tiles=getattr(b,attr)
        setattr(b,attr,dict(reversed(list(tiles.items()))))
    da=a.advance(.5,local_transport=True,
                 adaptive_boundary=True,trace_face_ledger=True)
    db=b.advance(.5,local_transport=True,
                 adaptive_boundary=True,trace_face_ledger=True)
    assert da==db
    assert a.to_dict()==b.to_dict()
