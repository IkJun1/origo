#!/usr/bin/env python3
"""Inspect cold disk paging: 6-region continuity, writer conflict and orphan GC.

This is a small, deterministic CPU reference, not a high-fidelity climate or
realistic I/O throughput benchmark. The World and complete field snapshot
should match an all-resident reference after each disk checkpoint.
"""
from __future__ import annotations

import json
import math
import tempfile
from pathlib import Path

import numpy as np

from systema.w_world.active_region_runtime import ActiveRegionFieldWorld
from systema.w_world.disk_region_store import DiskBackedRegionWorld
from systema.g_ecology.ecohydrology import SoilWaterGrid
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.fluids import SurfaceWater
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.w_world.region_residency import PagedRegionFieldWorld
from systema.k_mechanics.mechanics import Body
from systema.w_world.world import REGION_SIZE
from systema.w_world.world import World


def make():
    world=World(2052)
    world.add_body(Body('boundary-probe',(REGION_SIZE-.4,1.,20.),
                        (3.,0.,0.)))
    surface={}
    soil={}
    heat={}
    gas={}
    for x in range(3):
        for y in range(2):
            key=(x,y)
            surface[key]=SurfaceWater(
                np.full((2,2),.15+.03*x+.015*y),
                np.zeros((2,2)),1.,.04)
            soil[key]=SoilWaterGrid(
                np.full((2,2),.22+.07*x+.03*y),
                np.ones((2,2)),hydraulic_diffusivity_m2_s=.1)
            cube=lambda v:np.full((2,2,2),v,dtype=float)
            heat[key]=HeatField3D(
                cube(280.+8*x+2*y),cube(2.),cube(3.),cube(.5),1.)
            gas[key]=GasSpeciesField3D(
                (2,2,2),1.,.1,
                {'O2':cube(.15+.02*x),'CO2':cube(.03+.008*y)})
    return ActiveRegionFieldWorld(world,surface,soil,heat,gas)


def run():
    reference=make()
    pager=PagedRegionFieldWorld(
        ActiveRegionFieldWorld.from_dict(reference.to_dict()))
    for key,mode in (((0,1),'DORMANT'),((1,0),'UNLOADED'),
                     ((2,1),'UNLOADED')):
        pager.transition(key,mode)
    with tempfile.TemporaryDirectory(prefix='systema-disk-') as tmp:
        root=Path(tmp)/'world'
        store=DiskBackedRegionWorld.create(root,pager)
        assert store.materialized_snapshot()==reference.to_dict()
        old_writer=DiskBackedRegionWorld.load(root)
        ticks=12
        for step in range(ticks):
            store.advance(.025)
            reference.advance(.025)
            if store.materialized_snapshot()!=reference.to_dict():
                raise AssertionError(f'disk physics diverged at step {step}')
            if step in (3,8):
                store=DiskBackedRegionWorld.load(root)
                if store.materialized_snapshot()!=reference.to_dict():
                    raise AssertionError('disk checkpoint reload diverged')
        completed=store.materialized_snapshot()
        actor_promoted_to_active=(store.region_modes[(1,0)]=='ACTIVE' and
            completed['world']['mechanics']['bodies'][0]['position'][0]>REGION_SIZE)
        logged_crossings=[event for event in completed['world']['log']
                          if event.get('type')=='body_region_transition']
        crossing_journal_correct=(len(logged_crossings)==1 and
            logged_crossings[0]['body_id']=='boundary-probe' and
            logged_crossings[0]['from_region']==[0,0] and
            logged_crossings[0]['to_region']==[1,0])
        if not actor_promoted_to_active or not crossing_journal_correct:
            raise AssertionError('CPU body destination / region event journal is incorrect')
        stale_rejected=False
        try:
            old_writer.advance(.025)
        except RuntimeError as exc:
            stale_rejected='stale world manifest' in str(exc)
        if not stale_rejected:
            raise AssertionError('stale writer was permitted to overwrite the world')
        before_gc=DiskBackedRegionWorld.load(root).materialized_snapshot()
        # Confirm disk-backed single-tile inspection reconstructs exactly the
        # corresponding owner, while not hydrating the entire physical World.
        by_key={(row['x'],row['y']):row for row in before_gc['active_tiles']}
        partial_read_verified=True
        for key in sorted(store.region_modes):
            row=store.read_region(key)
            expected={name:by_key[key].get(name)
                      for name in ('surface','soil','heat','gas')}
            if row['fields']!=expected or row['world_time_s']!=store.world_time_s:
                partial_read_verified=False
                break
        if not partial_read_verified:
            raise AssertionError('single-region storage query diverged from World')
        garbage=store.garbage_collect(dry_run=True)
        if garbage['orphan_blob_count']<1:
            raise AssertionError('expected some old unreferenced compressed generations')
        removed=store.garbage_collect(dry_run=False)
        remaining=store.garbage_collect(dry_run=True)
        if (removed['removed_blob_count']!=garbage['orphan_blob_count'] or
            remaining['orphan_blob_count']!=0 or
            store.materialized_snapshot()!=before_gc):
            raise AssertionError('safe orphan pruning altered authoritative state')
        if DiskBackedRegionWorld.load(root).materialized_snapshot()!=reference.to_dict():
            raise AssertionError('post-prune restart diverged')
        manifest_size=store.manifest_path.stat().st_size
        blob_bytes=sum(p.stat().st_size for p in (root/'blobs').glob('*.zlib'))
        report=dict(
            schema=1,
            domain='W02 reference cold UNLOADED file-backed region states',
            authoritative_clock_s=store.world_time_s,
            simulated_ticks=ticks,regions=6,
            unloaded_regions=sum(
                v=='UNLOADED' for v in store.region_modes.values()),
            manifest_bytes=manifest_size,
            retained_blob_bytes=blob_bytes,
            gc_reclaimed_bytes=garbage['orphan_bytes'],
            stale_writer_rejected=stale_rejected,
            one_region_query_matches_full_state=partial_read_verified,
            crossing_body_region_promoted=actor_promoted_to_active,
            substep_bracketed_crossing_event_persisted=crossing_journal_correct,
            all_resident_state_parity=True,
            restart_identical=True,
            limitation='all tile physics materialized during each step; not multirate or peak RAM bound',
            all_passed=True,
        )
        return report


def main():
    report=run()
    path=Path('output/disk_region_validation.json')
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(report,indent=2,sort_keys=True)+'\n',
                    encoding='utf-8')
    print(json.dumps(report,indent=2,sort_keys=True))
    return 0 if report['all_passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
