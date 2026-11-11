"""W02 cold disk paging: immutable blobs, atomic World manifest and replay."""
import json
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
from systema.w_world.world import World, REGION_SIZE


def build(*, shape=(3,2)):
    world=World(1337)
    surface={}
    soil={}
    heat={}
    gas={}
    for i in range(shape[0]):
        for j in range(shape[1]):
            key=(i,j)
            surface[key]=SurfaceWater(
                np.full((2,2),.2+.03*i+.01*j),np.zeros((2,2)),1.,.04)
            soil[key]=SoilWaterGrid(
                np.full((2,2),.3+.06*i+.02*j),np.ones((2,2)),
                hydraulic_diffusivity_m2_s=.1)
            v=lambda x:np.full((2,2,2),x,dtype=float)
            heat[key]=HeatField3D(v(290.+5*i+j),v(2.),v(1.),v(.3),1.)
            gas[key]=GasSpeciesField3D(
                (2,2,2),1.,.1,
                {'O2':v(.2+.02*i),'CO2':v(.03+.01*j)})
    return ActiveRegionFieldWorld(world,surface,soil,heat,gas)


def disk_and_reference(tmp_path):
    reference=build()
    pager=PagedRegionFieldWorld(
        ActiveRegionFieldWorld.from_dict(reference.to_dict()))
    pager.transition((1,0),'DORMANT')
    pager.transition((1,1),'UNLOADED')
    pager.transition((2,0),'UNLOADED')
    store=DiskBackedRegionWorld.create(tmp_path/'world',pager)
    return store,reference


def test_unloaded_regions_are_stored_as_real_blobs_not_b64_in_manifest(tmp_path):
    store,reference=disk_and_reference(tmp_path)
    blob_dir=tmp_path/'world'/'blobs'
    assert store.manifest_path.is_file()
    assert len(list(blob_dir.glob('*.zlib')))==2
    doc=json.loads(store.manifest_path.read_text())
    assert doc['manifest_sha256']==store.manifest['manifest_sha256']
    for record in doc['archived_tiles']:
        if record['mode']=='UNLOADED':
            assert 'payload_b64' not in record['archive']
            assert 'blob_sha256' in record['archive']
        else:
            assert record['mode']=='DORMANT'
            assert 'payload_b64' in record['archive']
    assert store.materialized_snapshot()==reference.to_dict()
    assert store.region_modes[(1,1)]=='UNLOADED'
    assert store.region_modes[(1,0)]=='DORMANT'


def test_disk_paged_and_full_ref_step_exact_parity_and_restart(tmp_path):
    store,reference=disk_and_reference(tmp_path)
    for step in range(20):
        store.advance(.025)
        reference.advance(.025)
        assert store.materialized_snapshot()==reference.to_dict()
        if step==9:
            store=DiskBackedRegionWorld.load(tmp_path/'world')
            assert store.materialized_snapshot()==reference.to_dict()
    assert store.world_time_s==pytest.approx(.5)
    assert DiskBackedRegionWorld.load(tmp_path/'world').materialized_snapshot()==reference.to_dict()


def test_local_solver_disk_paging_matches_reference_for_ten_ticks(tmp_path):
    store,reference=disk_and_reference(tmp_path)
    for step in range(10):
        actual=store.advance(.02,local_transport=True)
        reference.advance(.02,local_transport=True)
        assert actual['residency']['physics_mode']=='all-region-local-and-boundary-reference'
        assert store.materialized_snapshot()==reference.to_dict()
    assert actual['disk_store']['unloaded_blob_count']==2
    assert actual['disk_store']['peak_simulation_memory']=='not bounded by disk paging'


def test_disk_transition_and_focus_policy_preserve_inventories(tmp_path):
    store,reference=disk_and_reference(tmp_path)
    store.transition((2,0),'ACTIVE')
    assert store.region_modes[(2,0)]=='ACTIVE'
    assert store.materialized_snapshot()==reference.to_dict()
    store.transition((2,0),'UNLOADED')
    assert store.region_modes[(2,0)]=='UNLOADED'
    report=store.set_focus_residency(
        [(2*REGION_SIZE+1.,REGION_SIZE+1.,5.)],
        active_radius_chunks=0,background_radius_chunks=1,
        dormant_radius_chunks=2)
    assert report['observer_region_centers']==[[2,1]]
    assert store.region_modes[(2,1)]=='ACTIVE'
    assert store.materialized_snapshot()==reference.to_dict()
    assert DiskBackedRegionWorld.load(tmp_path/'world').materialized_snapshot()==reference.to_dict()


def test_corrupt_blob_rejected_before_any_world_resume(tmp_path):
    store,_=disk_and_reference(tmp_path)
    item=next(e for e in store.manifest['archived_tiles']
              if e['mode']=='UNLOADED')
    path=store._blob_path(item['archive']['blob_sha256'])
    path.write_bytes(b'broken blob payload')
    with pytest.raises(ValueError,match='SHA256'):
        DiskBackedRegionWorld.load(tmp_path/'world')
    with pytest.raises(ValueError,match='SHA256'):
        store.advance(.02)


def test_manifest_tampering_rejected(tmp_path):
    store,_=disk_and_reference(tmp_path)
    doc=json.loads(store.manifest_path.read_text())
    doc['resident_modes'][0]['mode']='UNLOADED'
    store.manifest_path.write_text(json.dumps(doc))
    with pytest.raises(ValueError,match='manifest SHA256'):
        DiskBackedRegionWorld.load(tmp_path/'world')


def test_failed_cfl_step_does_not_replace_disk_manifest_or_world_time(tmp_path):
    store,reference=disk_and_reference(tmp_path)
    old=store.manifest_path.read_bytes()
    initial=store.materialized_snapshot()
    with pytest.raises(ValueError,match='CFL'):
        store.advance(10.)
    assert store.manifest_path.read_bytes()==old
    assert store.materialized_snapshot()==initial
    assert store.world_time_s==0.


def test_disk_write_failure_keeps_previous_generation_valid(tmp_path,monkeypatch):
    store,reference=disk_and_reference(tmp_path)
    old=store.manifest_path.read_bytes()
    def fail(_):
        raise OSError('simulated disk-full')
    monkeypatch.setattr(store,'_write_blob',fail)
    with pytest.raises(OSError,match='disk-full'):
        store.advance(.02)
    assert store.manifest_path.read_bytes()==old
    assert store.world_time_s==0.
    assert DiskBackedRegionWorld.load(tmp_path/'world').materialized_snapshot()==reference.to_dict()


def test_reject_accidental_world_overwrite(tmp_path):
    store,reference=disk_and_reference(tmp_path)
    with pytest.raises(FileExistsError,match='already exists'):
        DiskBackedRegionWorld.create(
            tmp_path/'world',
            PagedRegionFieldWorld(
                ActiveRegionFieldWorld.from_dict(reference.to_dict())))
    assert store.materialized_snapshot()==reference.to_dict()


def test_optional_zero_flux_culling_disk_checkpoint_is_consistent(tmp_path):
    runtime=build(shape=(2,1))
    for key in runtime.surface_tiles:
        runtime.surface_tiles[key].depth[:]=.1
        runtime.surface_tiles[key].terrain[:]=0.
        runtime.soil_tiles[key].water_m3[:]=.2
        runtime.heat_tiles[key].temperature[:]=300.
        runtime.gas_tiles[key].concentrations['O2'][:]=.1
        runtime.gas_tiles[key].concentrations['CO2'][:]=.02
    ref=ActiveRegionFieldWorld.from_dict(runtime.to_dict())
    pager=PagedRegionFieldWorld(runtime)
    pager.transition((1,0),'UNLOADED')
    store=DiskBackedRegionWorld.create(tmp_path/'uniform',pager)
    previous_sha=next(e['archive']['blob_sha256'] for e
                      in store.manifest['archived_tiles'])
    for _ in range(5):
        result=store.advance(.02,cull_zero_flux=True)
        ref.advance(.02)
        assert result['residency']['zero_flux_culled_tiles']==1
        assert store.materialized_snapshot()==ref.to_dict()
    assert store.world_time_s==pytest.approx(.1)
    assert next(e['archive']['blob_sha256'] for e
                in store.manifest['archived_tiles'])==previous_sha



def test_stale_second_writer_rejected_without_overwriting_new_clock(tmp_path):
    first,reference=disk_and_reference(tmp_path)
    stale=DiskBackedRegionWorld.load(tmp_path/'world')
    old_manifest_sha=stale.manifest['manifest_sha256']
    first.advance(.02)
    committed=first.materialized_snapshot()
    current_bytes=first.manifest_path.read_bytes()
    with pytest.raises(RuntimeError,match='stale world manifest generation'):
        stale.advance(.02)
    assert first.manifest_path.read_bytes()==current_bytes
    assert stale.manifest['manifest_sha256']==old_manifest_sha
    reloaded=DiskBackedRegionWorld.load(tmp_path/'world')
    assert reloaded.materialized_snapshot()==committed
    assert reloaded.world_time_s==pytest.approx(.02)


def test_stale_transition_and_focus_cannot_erase_other_process_commit(tmp_path):
    first,_=disk_and_reference(tmp_path)
    stale=DiskBackedRegionWorld.load(tmp_path/'world')
    first.transition((2,0),'ACTIVE')
    old=first.manifest_path.read_bytes()
    with pytest.raises(RuntimeError,match='stale'):
        stale.transition((2,0),'UNLOADED')
    with pytest.raises(RuntimeError,match='stale'):
        stale.set_focus_residency([(1.,1.,1.)],
                                 active_radius_chunks=0,
                                 background_radius_chunks=1,
                                 dormant_radius_chunks=2)
    assert first.manifest_path.read_bytes()==old
    reloaded=DiskBackedRegionWorld.load(tmp_path/'world')
    assert reloaded.region_modes[(2,0)]=='ACTIVE'


def test_missing_manifest_never_permits_stale_writer_recreation(tmp_path):
    first,_=disk_and_reference(tmp_path)
    old_time=first.world_time_s
    first.manifest_path.unlink()
    with pytest.raises(RuntimeError,match='disappeared'):
        first.advance(.02)
    assert not first.manifest_path.exists()
    assert first.world_time_s==old_time


def test_symlink_manifest_rejected_without_replacing_target(tmp_path):
    first,_=disk_and_reference(tmp_path)
    safe_target=tmp_path/'unrelated.txt'
    safe_target.write_text('do not modify')
    first.manifest_path.unlink()
    first.manifest_path.symlink_to(safe_target)
    with pytest.raises(ValueError,match='symbolic link'):
        first.advance(.02)
    assert safe_target.read_text()=='do not modify'


def test_create_uses_same_lock_and_rejects_second_writer(tmp_path):
    first,_=disk_and_reference(tmp_path)
    original=first.manifest_path.read_bytes()
    second_pager=PagedRegionFieldWorld(build())
    with pytest.raises(FileExistsError,match='already exists'):
        DiskBackedRegionWorld.create(tmp_path/'world',second_pager)
    assert original==first.manifest_path.read_bytes()


def test_corrupted_current_manifest_rejects_cached_writer_before_commit(tmp_path):
    first,_=disk_and_reference(tmp_path)
    doc=json.loads(first.manifest_path.read_text())
    doc['resident_modes'][0]['mode']='DORMANT'
    first.manifest_path.write_text(json.dumps(doc))
    previous=first.manifest_path.read_bytes()
    with pytest.raises(ValueError,match='checksum invalid'):
        first.transition((2,0),'ACTIVE')
    assert first.manifest_path.read_bytes()==previous



def test_orphan_blob_collection_dry_run_and_commit_preserving_physics(tmp_path):
    store,reference=disk_and_reference(tmp_path)
    before_files={p.name for p in (store.root/'blobs').glob('*.zlib')}
    assert store.garbage_collect()=={
        'dry_run':True,'live_blob_count':2,'orphan_blob_count':0,
        'orphan_bytes':0,'removed_blob_count':0}
    store.advance(.025)
    reference.advance(.025)
    live=DiskBackedRegionWorld.load(store.root).materialized_snapshot()
    assert live==reference.to_dict()
    survey=store.garbage_collect(dry_run=True)
    assert survey['live_blob_count']==2
    assert survey['orphan_blob_count']>=1
    assert survey['orphan_bytes']>0
    assert before_files <= {p.name for p in (store.root/'blobs').glob('*.zlib')}
    assert store.garbage_collect(dry_run=False)['removed_blob_count']==survey['orphan_blob_count']
    assert store.garbage_collect(dry_run=True)['orphan_blob_count']==0
    assert DiskBackedRegionWorld.load(store.root).materialized_snapshot()==live
    store.advance(.025)
    reference.advance(.025)
    assert store.materialized_snapshot()==reference.to_dict()


def test_refuse_gc_on_stale_reader_without_pruning_committed_blob(tmp_path):
    live,_=disk_and_reference(tmp_path)
    stale=DiskBackedRegionWorld.load(live.root)
    live.advance(.025)
    files_before={p.name for p in (live.root/'blobs').glob('*.zlib')}
    with pytest.raises(RuntimeError,match='stale'):
        stale.garbage_collect(dry_run=False)
    assert {p.name for p in (live.root/'blobs').glob('*.zlib')}==files_before
    assert DiskBackedRegionWorld.load(live.root).world_time_s==pytest.approx(.025)


def test_refuse_gc_on_corrupt_live_blob_and_preserve_orphans(tmp_path):
    live,_=disk_and_reference(tmp_path)
    live.advance(.025)
    item=next(e for e in live.manifest['archived_tiles']
              if e['mode']=='UNLOADED')
    path=live._blob_path(item['archive']['blob_sha256'])
    oldfiles={p.name for p in (live.root/'blobs').glob('*.zlib')}
    path.write_bytes(b'corrupted live tile')
    with pytest.raises(ValueError,match='SHA256'):
        live.garbage_collect(dry_run=False)
    assert {p.name for p in (live.root/'blobs').glob('*.zlib')}==oldfiles


def test_garbage_collector_rejects_invalid_mode_and_preserves_unknown_files(tmp_path):
    live,_=disk_and_reference(tmp_path)
    extra=live.root/'blobs'/'user-notes.txt'
    extra.write_text('retain')
    with pytest.raises(ValueError,match='boolean'):
        live.garbage_collect(dry_run='false')
    report=live.garbage_collect(dry_run=False)
    assert report['removed_blob_count']==0
    assert extra.read_text()=='retain'



def test_stale_reader_must_reload_before_hydrating_old_blob_generation(tmp_path):
    first,_=disk_and_reference(tmp_path)
    stale=DiskBackedRegionWorld.load(first.root)
    first.advance(.025)
    with pytest.raises(RuntimeError,match='stale world manifest generation'):
        stale.materialized_snapshot()
    fresh=DiskBackedRegionWorld.load(first.root)
    assert fresh.materialized_snapshot()==first.materialized_snapshot()


def test_manifest_and_blob_reader_uses_shared_lock_against_gc(tmp_path):
    import threading

    store,_=disk_and_reference(tmp_path)
    acquired=threading.Event()
    release=threading.Event()
    started=threading.Event()
    done=threading.Event()
    failures=[]

    def blocking_writer():
        try:
            with store._exclusive_writer():
                acquired.set()
                if not release.wait(5.):
                    raise AssertionError('exclusive writer was not released')
        except Exception as exc:
            failures.append(exc)

    def competing_reader():
        try:
            started.set()
            opened=DiskBackedRegionWorld.load(store.root)
            assert opened.materialized_snapshot()==store.materialized_snapshot()
        except Exception as exc:
            failures.append(exc)
        finally:
            done.set()

    writer=threading.Thread(target=blocking_writer,daemon=True)
    reader=threading.Thread(target=competing_reader,daemon=True)
    writer.start()
    try:
        assert acquired.wait(5.)
        reader.start()
        assert started.wait(5.)
        # Reader must remain blocked while writer is holding the exclusive
        # lock, so no mixed manifest+blob checkpoint can be observed.
        assert not done.wait(.15)
    finally:
        release.set()
        writer.join(timeout=5.)
        if reader.is_alive():
            reader.join(timeout=5.)
    assert not writer.is_alive() and not reader.is_alive()
    assert done.is_set()
    assert not failures



def test_posix_lock_serializes_an_actual_child_process(tmp_path):
    import os
    import select
    import subprocess
    import sys

    if os.name != 'posix':
        pytest.skip('Linux/POSIX fcntl file locking contract')
    store,_=disk_and_reference(tmp_path)
    child_script=(
        "import fcntl,sys\n"
        "p=sys.argv[1]\n"
        "with open(p, 'a+b') as f:\n"
        " print('ready',flush=True)\n"
        " fcntl.flock(f.fileno(),fcntl.LOCK_EX)\n"
        " print('acquired',flush=True)\n"
        " fcntl.flock(f.fileno(),fcntl.LOCK_UN)\n"
    )
    child=None
    try:
        with store._exclusive_writer():
            child=subprocess.Popen(
                [sys.executable,'-c',child_script,
                 str(store.root/'world.lock')],
                stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                text=True)
            assert child.stdout.readline().strip()=='ready'
            ready,_,_=select.select([child.stdout],[],[],.15)
            assert ready==[], 'child acquired a second writer lock simultaneously'
        out,err=child.communicate(timeout=5.)
        assert child.returncode==0,err
        assert out.strip()=='acquired'
    finally:
        if child is not None and child.poll() is None:
            child.kill()
            child.communicate()



def test_manifest_replace_failure_keeps_old_world_and_recoverable_orphans(tmp_path,monkeypatch):
    import os
    from pathlib import Path

    store,reference=disk_and_reference(tmp_path)
    old_manifest=store.manifest_path.read_bytes()
    old_snapshot=store.materialized_snapshot()
    original_replace=os.replace
    def fail_only_manifest(src,dst):
        if Path(dst)==store.manifest_path:
            raise OSError('simulated power loss before manifest replace')
        return original_replace(src,dst)
    with monkeypatch.context() as patch:
        patch.setattr(os,'replace',fail_only_manifest)
        with pytest.raises(OSError,match='power loss'):
            store.advance(.025)
    assert store.manifest_path.read_bytes()==old_manifest
    assert store.materialized_snapshot()==old_snapshot
    recovered=DiskBackedRegionWorld.load(store.root)
    assert recovered.materialized_snapshot()==reference.to_dict()
    orphan=recovered.garbage_collect(dry_run=True)
    assert orphan['orphan_blob_count']>=1
    recovered.garbage_collect(dry_run=False)
    assert DiskBackedRegionWorld.load(store.root).materialized_snapshot()==old_snapshot



def test_single_region_read_matches_full_snapshot_without_loading_all_owners(tmp_path,monkeypatch):
    store,_=disk_and_reference(tmp_path)
    full=store.materialized_snapshot()
    indexed={(e['x'],e['y']):e for e in full['active_tiles']}
    assert store.region_modes[(0,0)]=='ACTIVE'
    assert store.region_modes[(1,0)]=='DORMANT'
    assert store.region_modes[(1,1)]=='UNLOADED'
    monkeypatch.setattr(store,'_inflate',
                        lambda: (_ for _ in ()).throw(
                            AssertionError('must not hydrate entire World')))
    for key in ((0,0),(1,0),(1,1)):
        record=store.read_region(key)
        assert record['region']==list(key)
        assert record['mode']==store.region_modes[key]
        assert record['world_time_s']==0.
        assert record['revision_sha256']==store.manifest['manifest_sha256']
        fields={name:indexed[key].get(name)
                for name in ('surface','soil','heat','gas')}
        assert record['fields']==fields
        record['fields']['surface']['depth'][0][0]=-123.
        assert store.read_region(key)['fields']==fields


def test_single_region_read_after_step_uses_new_epoch_and_disk_blob(tmp_path):
    store,reference=disk_and_reference(tmp_path)
    first=store.read_region((1,1))
    store.advance(.025)
    reference.advance(.025)
    second=store.read_region((1,1))
    assert second['world_time_s']==pytest.approx(.025)
    assert second['revision_sha256']!=first['revision_sha256']
    snapshot=store.materialized_snapshot()
    chosen=next(e for e in snapshot['active_tiles']
                if (e['x'],e['y'])==(1,1))
    assert second['fields']['heat']==chosen['heat']
    assert second['fields']['soil']==chosen['soil']


def test_stale_or_unregistered_single_region_queries_refuse_old_snapshot(tmp_path):
    store,_=disk_and_reference(tmp_path)
    stale=DiskBackedRegionWorld.load(store.root)
    with pytest.raises(ValueError,match='region has no registered'):
        store.read_region((10,10))
    with pytest.raises(ValueError,match='region key'):
        store.read_region((True,0))
    store.advance(.025)
    with pytest.raises(RuntimeError,match='stale'):
        stale.read_region((1,1))
    reloaded=DiskBackedRegionWorld.load(store.root)
    assert reloaded.read_region((1,1))['world_time_s']==pytest.approx(.025)


def test_single_tile_query_rejects_corrupt_disk_blob(tmp_path):
    store,_=disk_and_reference(tmp_path)
    item=next(e for e in store.manifest['archived_tiles']
              if e['mode']=='UNLOADED')
    path=store._blob_path(item['archive']['blob_sha256'])
    path.write_bytes(b'forged region')
    key=(item['x'],item['y'])
    with pytest.raises(ValueError,match='SHA256'):
        store.read_region(key)
