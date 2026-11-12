#!/usr/bin/env python3
"""Quantitative region paging baseline: zero omitted physics vs all-resident World.

4x3 adjacent 128m regions each with 2x2 surface/soil and 2x2x2 heat/O2/CO2.
Every region is re-integrated at the exact World step while paged regions
return to compressed ownership after each commit. Report resident ndarray
storage bytes, NOT a total-RSS/peak-memory or full W02 LOD benchmark.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import numpy as np

from systema.w_world.active_region_runtime import ActiveRegionFieldWorld
from systema.g_ecology.ecohydrology import SoilWaterGrid
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.fluids import SurfaceWater
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.w_world.region_residency import PagedRegionFieldWorld
from systema.w_world.world import World, REGION_SIZE


def make() -> ActiveRegionFieldWorld:
    world=World(seed=8167)
    world.enable_terrain(cell_m=32., amplitude_m=.4)
    s, w, h, g={},{},{},{}
    dx=REGION_SIZE/2.
    shape=(2,2,2)
    fill=lambda v:np.full(shape,v,dtype=float)
    for x in range(4):
        for y in range(3):
            key=(x,y)
            bed=world.terrain.grid((x*REGION_SIZE,y*REGION_SIZE),
                                   (2,2),dx)
            s[key]=SurfaceWater(np.full((2,2),.15+.02*x+.05*y),
                                bed,dx,.025)
            w[key]=SoilWaterGrid(np.full((2,2),.2+.09*x+.025*y),
                                 np.ones((2,2)),
                                 hydraulic_diffusivity_m2_s=2000.)
            h[key]=HeatField3D(fill(282.+4*x+y),fill(1.),
                               fill(1.),fill(500.),dx)
            g[key]=GasSpeciesField3D(
                shape,dx,diffusion_m2_s=1500.,
                concentrations={'O2':fill(.15+.02*x),
                                'CO2':fill(.02+.01*y)})
    return ActiveRegionFieldWorld(world,s,w,h,g)


def array_bytes(runtime):
    total=0
    for group in (runtime.surface_tiles, runtime.soil_tiles,
                  runtime.heat_tiles):
        for obj in group.values():
            for key in ('depth','terrain','water_m3','capacity_m3',
                        'temperature','density','cp','conductivity'):
                value=getattr(obj,key,None)
                if isinstance(value,np.ndarray):
                    total+=value.nbytes
    if runtime.gas_tiles is not None:
        for obj in runtime.gas_tiles.values():
            total+=sum(a.nbytes for a in obj.concentrations.values())
    return total


def signature(snapshot):
    content=json.dumps(snapshot,sort_keys=True,separators=(',',':'),
                       allow_nan=False).encode()
    return hashlib.sha256(content).hexdigest()


def zero_face_culling_reference() -> dict:
    """Controlled flat, zero-gradient reference, not terrain-calibrated LOD."""
    full=make()
    for key in full.surface_tiles:
        full.surface_tiles[key].terrain[:]=0.
        full.surface_tiles[key].depth[:]=.3
        full.soil_tiles[key].water_m3[:]=.45
        full.heat_tiles[key].temperature[:]=300.
        full.gas_tiles[key].concentrations['O2'][:]=.22
        full.gas_tiles[key].concentrations['CO2'][:]=.03
    pager=PagedRegionFieldWorld(
        ActiveRegionFieldWorld.from_dict(full.to_dict()))
    for key in sorted(full.surface_tiles):
        if key != (0,0):
            pager.transition(key,'UNLOADED')
    skipped=[]
    for tick in range(30):
        full.advance(.025)
        result=pager.advance(.025,cull_zero_flux=True)
        skipped.append(result['residency']['zero_flux_culled_tiles'])
        if pager.materialized_snapshot()!=full.to_dict():
            raise AssertionError(f'zero-face cull diverged at tick {tick}')
    if min(skipped)!=11:
        raise AssertionError('all eleven provably closed regions should remain paged')
    return dict(flat_controlled_reference=True,
                exact_state_parity=True,
                simulated_ticks=len(skipped),
                archived_tiles_without_boundary_integration=min(skipped),
                cold_resident_arrays_only=True,
                limitation='culling proves zero inter-region face flux only; no local climate or internal PDE LOD')


def main():
    full=make()
    pager=PagedRegionFieldWorld(
        ActiveRegionFieldWorld.from_dict(full.to_dict()))
    pager.transition((0,0),'BACKGROUND')
    for key in ((1,0),(1,1),(2,0),(2,1),(2,2)):
        pager.transition(key,'DORMANT')
    for key in ((3,0),(3,1),(3,2)):
        pager.transition(key,'UNLOADED')
    full_array_bytes=array_bytes(full)
    paged_array_bytes=array_bytes(pager.runtime)
    assert paged_array_bytes<full_array_bytes
    assert pager.materialized_snapshot()==full.to_dict()
    for tick in range(40):
        reference=full.advance(.025)
        actual=pager.advance(.025)
        if actual['boundary'] != reference['boundary']:
            raise AssertionError(f'flux differs on tick {tick}')
        if pager.materialized_snapshot()!=full.to_dict():
            raise AssertionError(f'physical owners differ on tick {tick}')
        if tick in (10,22,32):
            pager.transition((2,2),'ACTIVE')
            pager.transition((2,2),'DORMANT')
    checkpoint=pager.to_dict()
    restored=PagedRegionFieldWorld.from_dict(checkpoint)
    assert restored.to_dict()==checkpoint
    assert restored.advance(.025)==pager.advance(.025)
    assert restored.to_dict()==pager.to_dict()
    assert pager.materialized_snapshot()!=full.to_dict()  # resumed one further step
    culling=zero_face_culling_reference()
    result=dict(
        experiment='W02 lossless residency and optional proven zero-face culling',
        quiescent_zero_face_reference=culling,
        world_regions=12,region_size_m=REGION_SIZE,
        surface_cells_per_region=4,field_3d_cells_per_region=8,
        simulated_time_s=pager.runtime.world.time,
        full_resident_ndarray_bytes=full_array_bytes,
        paged_resident_ndarray_bytes=paged_array_bytes,
        resident_array_reduction_fraction=1-paged_array_bytes/full_array_bytes,
        archived_count=len(pager.archives),
        archive_bytes=sum(len(x['payload_b64'])*3//4 for x in pager.archives.values()),
        final_materialized_sha256=signature(pager.materialized_snapshot()),
        deterministic_restart=True,flux_equal_to_all_resident=True,
        scope_limit='peak step memory remains all-region; no dormant coarse solver',
    )
    dest=Path('output/region_residency_validation.json')
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n',
                    encoding='utf-8')
    print(json.dumps(result,indent=2,sort_keys=True))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
