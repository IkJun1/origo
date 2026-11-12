"""Crash-consistent disk-backed residency for active-region field snapshots.

UNLOADED tiles are stored as content-addressed compressed blobs on disk,
not retained as NumPy arrays or Base64 strings in the runtime manifest.
The single atomic manifest replace is the authoritative commit point.
Immutable blobs are written *first*: a failed/incomplete new run leaves
the previous manifest and its referenced region blobs valid. Orphan blobs
may be garbage-collected separately after a failure.

Every advance reconstructs the necessary reference CPU simulation in memory,
then re-archives unloaded tiles. Peak computation RAM remains unbounded by
this store; this is real *cold-state disk paging*, not a finished out-of-core
multirate physics solver or native engine checkpoint.
"""
from __future__ import annotations

import base64
import fcntl
import stat
from contextlib import contextmanager
import binascii
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

from systema.w_world.region_residency import PagedRegionFieldWorld, MAX_RAW_TILE_BYTES, _read_archive, _region

STORE_VERSION = 1
MAX_MANIFEST_BYTES = 64_000_000
MAX_BLOB_BYTES = MAX_RAW_TILE_BYTES + 4096


def _canonical(record):
    return json.dumps(record, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False).encode('utf-8')


def _checksum(payload):
    return hashlib.sha256(payload).hexdigest()


def _is_digest(value):
    return isinstance(value,str) and re.fullmatch(r'[a-f0-9]{64}',value) is not None


class DiskBackedRegionWorld:
    """Persistent manifest + immutable blob adapter for PagedRegionFieldWorld."""

    def __init__(self, root: str | Path, manifest: dict):
        self.root = Path(root)
        self.manifest = manifest

    @property
    def manifest_path(self):
        return self.root/'world_manifest.json'

    def _blob_path(self, digest):
        if not _is_digest(digest):
            raise ValueError('invalid content-addressed blob SHA256')
        return self.root/'blobs'/(digest+'.zlib')

    @classmethod
    def create(cls, root: str | Path, paged: PagedRegionFieldWorld):
        """Create a new persistent world; refuses to overwrite existing state."""
        if not isinstance(paged,PagedRegionFieldWorld):
            raise ValueError('a paged active field world is required')
        root=Path(root)
        if (root/'world_manifest.json').exists():
            raise FileExistsError('disk-backed World manifest already exists')
        instance=cls(root,{})
        instance._commit(paged)
        return instance

    @classmethod
    def load(cls, root: str | Path):
        """Read manifest and verify every referenced immutable blob."""
        instance=cls(root,{})
        with instance._shared_reader():
            path=instance.manifest_path
            if path.is_symlink() or path.stat().st_size>MAX_MANIFEST_BYTES:
                raise ValueError('invalid world manifest file')
            document=json.loads(path.read_text(encoding='utf-8'))
            if (not isinstance(document,dict) or
                document.get('store_version')!=STORE_VERSION or
                not _is_digest(document.get('manifest_sha256'))):
                raise ValueError('invalid world manifest format')
            digest=document['manifest_sha256']
            body={k:v for k,v in document.items() if k!='manifest_sha256'}
            if _checksum(_canonical(body))!=digest:
                raise ValueError('world manifest SHA256 mismatch')
            instance.manifest=document
            instance._inflate()  # guard immutable blobs until checksum verified
        return instance

    def _read_blob(self, digest):
        path=self._blob_path(digest)
        if path.is_symlink() or not path.is_file() or path.stat().st_size>MAX_BLOB_BYTES:
            raise ValueError('missing, oversized or unsafe regional blob')
        data=path.read_bytes()
        if _checksum(data)!=digest:
            raise ValueError('regional blob SHA256 mismatch')
        return data

    def _inflate(self) -> PagedRegionFieldWorld:
        """Reconstruct all archives transiently; none remain owned by this store."""
        if not self.manifest or self.manifest.get('store_version')!=STORE_VERSION:
            raise ValueError('missing persistent World manifest')
        if not isinstance(self.manifest.get('resident_runtime'),dict):
            raise ValueError('missing resident World record')
        archived=[]
        for entry in self.manifest.get('archived_tiles',()):
            record=dict(entry)
            archive=dict(record['archive'])
            if record['mode']=='UNLOADED':
                digest=archive.pop('blob_sha256',None)
                data=self._read_blob(digest)
                archive['payload_b64']=base64.b64encode(data).decode('ascii')
            elif record['mode']=='DORMANT':
                if 'blob_sha256' in archive or 'payload_b64' not in archive:
                    raise ValueError('invalid dormant inline archive')
            else:
                raise ValueError('invalid archived tile residency mode')
            record['archive']=archive
            archived.append(record)
        paged=dict(version=1,
                   runtime=self.manifest['resident_runtime'],
                   resident_modes=self.manifest['resident_modes'],
                   archived_tiles=archived)
        return PagedRegionFieldWorld.from_dict(paged)

    def _write_blob(self, compressed):
        if len(compressed)>MAX_BLOB_BYTES:
            raise ValueError('regional archive exceeds blob size budget')
        digest=_checksum(compressed)
        dest=self._blob_path(digest)
        dest.parent.mkdir(parents=True,exist_ok=True)
        if dest.exists() or dest.is_symlink():
            if self._read_blob(digest)!=compressed:
                raise ValueError('existing content-addressed blob is inconsistent')
            return digest
        temporary=None
        try:
            with tempfile.NamedTemporaryFile(
                mode='wb',dir=dest.parent,prefix='.tile-',delete=False
            ) as out:
                temporary=Path(out.name)
                out.write(compressed)
                out.flush()
                os.fsync(out.fileno())
            os.replace(temporary,dest)
            # Persist the new blob directory entry before any manifest can
            # begin referencing it after a process/system crash.
            if hasattr(os,'O_DIRECTORY'):
                handle=os.open(dest.parent,os.O_RDONLY|os.O_DIRECTORY)
                try:
                    os.fsync(handle)
                finally:
                    os.close(handle)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        return digest

    @contextmanager
    def _shared_reader(self):
        """Hold the same POSIX lock as writers while reading referenced blobs.

        Without it, garbage collection could remove an old blob after a
        reader loads its manifest but before its referenced data is decoded.
        """
        if self.root.is_symlink():
            raise ValueError('world root may not be a symbolic link')
        self.root.mkdir(parents=True,exist_ok=True)
        fd=os.open(self.root/'world.lock',
                   os.O_RDWR | os.O_CREAT | getattr(os,'O_NOFOLLOW',0),0o600)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError('world lock is not a regular file')
            fcntl.flock(fd,fcntl.LOCK_SH)
            try:
                yield
            finally:
                fcntl.flock(fd,fcntl.LOCK_UN)
        finally:
            os.close(fd)

    def _read_snapshot(self):
        """Return a coherent current copy without racing with blob pruning."""
        with self._shared_reader():
            self._verify_manifest_generation()
            return self._inflate()

    @contextmanager
    def _exclusive_writer(self):
        """Cross-process advisory lock: Linux/POSIX filesystem contract.

        Only writers using this API are protected. The lock is *not* a
        substitute for checking a stale in-memory checkpoint generation.
        """
        if self.root.is_symlink():
            raise ValueError('world root may not be a symbolic link')
        self.root.mkdir(parents=True, exist_ok=True)
        fd=os.open(
            self.root/'world.lock',
            os.O_RDWR | os.O_CREAT | getattr(os,'O_NOFOLLOW',0), 0o600)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError('world lock is not a regular file')
            fcntl.flock(fd, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)

    def _verify_manifest_generation(self):
        """Fail closed if any other process committed since our last load."""
        current=self.manifest_path
        expected=self.manifest.get('manifest_sha256')
        if current.is_symlink():
            raise ValueError('symbolic link world manifest is forbidden')
        if not current.exists():
            if expected is not None:
                raise RuntimeError('world manifest disappeared; reload required')
            return
        if expected is None:
            raise FileExistsError('disk-backed World manifest already exists')
        if not current.is_file() or current.stat().st_size>MAX_MANIFEST_BYTES:
            raise ValueError('invalid current world manifest file')
        try:
            document=json.loads(current.read_text(encoding='utf-8'))
            if not isinstance(document,dict):
                raise ValueError('invalid current world manifest')
            observed=document.get('manifest_sha256')
            if not _is_digest(observed):
                raise ValueError('invalid current world manifest revision')
            body={k:v for k,v in document.items() if k!='manifest_sha256'}
            if _checksum(_canonical(body))!=observed:
                raise ValueError('current world manifest checksum invalid')
        except (json.JSONDecodeError, UnicodeDecodeError,
                TypeError, OverflowError) as exc:
            raise ValueError('invalid current world manifest') from exc
        if observed!=expected:
            raise RuntimeError('stale world manifest generation; reload before writing')

    def _commit(self, paged: PagedRegionFieldWorld):
        """Serialize exactly one validated, current generation at a time."""
        with self._exclusive_writer():
            self._verify_manifest_generation()
            self._commit_under_lock(paged)

    def _commit_under_lock(self, paged: PagedRegionFieldWorld):
        """Write immutable blobs first and replace the manifest last."""
        if not isinstance(paged,PagedRegionFieldWorld):
            raise ValueError('paged world required')
        document=paged.to_dict()
        archive=[]
        for tile in document['archived_tiles']:
            record=dict(tile)
            payload=dict(record['archive'])
            if record['mode']=='UNLOADED':
                try:
                    compressed=base64.b64decode(
                        payload.pop('payload_b64'),validate=True)
                except (ValueError,binascii.Error) as exc:
                    raise ValueError('invalid region archive encoding') from exc
                payload['blob_sha256']=self._write_blob(compressed)
            record['archive']=payload
            archive.append(record)
        body=dict(store_version=STORE_VERSION,
                  resident_runtime=document['runtime'],
                  resident_modes=document['resident_modes'],
                  archived_tiles=archive)
        body['manifest_sha256']=_checksum(_canonical(body))
        encoded=_canonical(body)
        if len(encoded)>MAX_MANIFEST_BYTES:
            raise ValueError('world manifest exceeds reference size budget')
        self.root.mkdir(parents=True,exist_ok=True)
        temp=None
        try:
            with tempfile.NamedTemporaryFile(
                mode='wb',dir=self.root,prefix='.world-',delete=False
            ) as out:
                temp=Path(out.name)
                out.write(encoded)
                out.flush()
                os.fsync(out.fileno())
            os.replace(temp,self.manifest_path)
            # The atomic manifest rename is already committed. Avoid
            # reporting a failed *transaction* if best-effort durability sync
            # is unavailable: rolling back a replaced manifest is unsafe.
            if hasattr(os,'O_DIRECTORY'):
                try:
                    descriptor=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY)
                    try:
                        os.fsync(descriptor)
                    finally:
                        os.close(descriptor)
                except OSError:
                    pass
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)
        self.manifest=body

    def garbage_collect(self, *, dry_run: bool = True) -> dict:
        """List or remove *unreferenced* immutable regional blobs safely.

        A writer lock and an exact manifest-generation check prevent pruning
        a newly committed blob. Every live reference is checksum-verified
        before deletion. Unknown files/symlinks are never unlinked. This
        cannot protect files a non-cooperating external program manipulates.
        """
        if type(dry_run) is not bool:
            raise ValueError('garbage collection dry_run must be boolean')
        with self._exclusive_writer():
            self._verify_manifest_generation()
            self._inflate()  # fail-closed on a missing or corrupted live blob
            live={
                x['archive']['blob_sha256']
                for x in self.manifest['archived_tiles']
                if x['mode']=='UNLOADED'
            }
            blobdir=self.root/'blobs'
            orphan=[]
            saved_bytes=0
            if blobdir.is_dir() and not blobdir.is_symlink():
                for path in sorted(blobdir.iterdir()):
                    if (path.is_symlink() or not path.is_file() or
                        not re.fullmatch(r'[a-f0-9]{64}\.zlib',path.name)):
                        continue
                    if path.name[:-5] in live:
                        continue
                    size=path.stat().st_size
                    orphan.append(path.name)
                    saved_bytes+=size
                if not dry_run:
                    for name in orphan:
                        (blobdir/name).unlink()
                    if orphan and hasattr(os,'O_DIRECTORY'):
                        descriptor=os.open(blobdir,os.O_RDONLY|os.O_DIRECTORY)
                        try:
                            os.fsync(descriptor)
                        finally:
                            os.close(descriptor)
            return dict(dry_run=dry_run,live_blob_count=len(live),
                        orphan_blob_count=len(orphan),
                        orphan_bytes=saved_bytes,
                        removed_blob_count=0 if dry_run else len(orphan))

    def read_region(self, key: tuple[int, int]) -> dict:
        """Read ONE region without reconstructing the entire physical World.

        A shared lock pins the manifest generation and protects referenced
        compressed blobs from garbage collection until this one JSON record
        has been decoded. Result is independent of the stored manifest dict.
        Unloaded data never becomes a resident NumPy array through this API.
        """
        key=_region(key)
        with self._shared_reader():
            self._verify_manifest_generation()
            generation=self.manifest['manifest_sha256']
            clock=self.world_time_s
            for item in self.manifest['resident_runtime']['active_tiles']:
                if (item['x'],item['y'])==key:
                    mode=next(
                        (r['mode'] for r in self.manifest['resident_modes']
                         if (r['x'],r['y'])==key),None)
                    if mode not in ('ACTIVE','BACKGROUND'):
                        raise ValueError('invalid resident region mode in manifest')
                    record={name:copy.deepcopy(item.get(name))
                            for name in ('surface','soil','heat','gas')}
                    return dict(region=list(key),mode=mode,
                                world_time_s=clock,revision_sha256=generation,
                                fields=record)
            for item in self.manifest['archived_tiles']:
                if (item['x'],item['y'])!=key:
                    continue
                archive=dict(item['archive'])
                mode=item['mode']
                if mode=='UNLOADED':
                    compressed=self._read_blob(archive.pop('blob_sha256'))
                    archive['payload_b64']=base64.b64encode(compressed).decode('ascii')
                elif mode!='DORMANT':
                    raise ValueError('invalid archived region residency')
                record=_read_archive(archive,clock)
                return dict(region=list(key),mode=mode,
                            world_time_s=clock,revision_sha256=generation,
                            fields=record)
        raise ValueError('region has no registered physical owner')

    def materialized_snapshot(self):
        """Read full physical state without changing the persistent manifest."""
        return self._read_snapshot().materialized_snapshot()

    def advance(self, seconds, *, physics_step=1./120.,
                cull_zero_flux=False, local_transport=False,
                adaptive_boundary=False,max_boundary_substeps=128,
                trace_face_ledger=False,gas_heat_advection=False,
                thermal_buoyancy=False,buoyancy_reference_k=300.,
                wind_heat_exchange=False,wind_heat_reference_k=300.,
                radiative_heat_exchange=False,
                water_vapor_phase=False,phase_relaxation_s_inv=.5):
        candidate=self._read_snapshot()
        report=candidate.advance(
            seconds,physics_step=physics_step,
            cull_zero_flux=cull_zero_flux,
            local_transport=local_transport,
            adaptive_boundary=adaptive_boundary,
            max_boundary_substeps=max_boundary_substeps,
            trace_face_ledger=trace_face_ledger,
            gas_heat_advection=gas_heat_advection,
            thermal_buoyancy=thermal_buoyancy,
            buoyancy_reference_k=buoyancy_reference_k,
            wind_heat_exchange=wind_heat_exchange,
            wind_heat_reference_k=wind_heat_reference_k,
            radiative_heat_exchange=radiative_heat_exchange,
            water_vapor_phase=water_vapor_phase,
            phase_relaxation_s_inv=phase_relaxation_s_inv)
        self._commit(candidate)
        return dict(**report,disk_store={
            'manifest_path':str(self.manifest_path),
            'unloaded_blob_count':sum(
                entry['mode']=='UNLOADED'
                for entry in self.manifest['archived_tiles']),
            'persistence':'atomic-manifest-with-immutable-sha256-blobs',
            'peak_simulation_memory':'not bounded by disk paging',
        })

    def transition(self, key, target):
        candidate=self._read_snapshot()
        candidate.transition(key,target)
        self._commit(candidate)

    def set_focus_residency(self, positions_m, **kwargs):
        candidate=self._read_snapshot()
        report=candidate.set_focus_residency(positions_m,**kwargs)
        self._commit(candidate)
        return report

    @property
    def world_time_s(self):
        return self.manifest['resident_runtime']['world']['time']

    @property
    def region_modes(self):
        entries=self.manifest['resident_modes']+self.manifest['archived_tiles']
        return {(e['x'],e['y']):e['mode'] for e in entries}
