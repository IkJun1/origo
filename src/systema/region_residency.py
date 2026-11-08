"""Lossless ACTIVE/BACKGROUND/DORMANT/UNLOADED *residency* for System A.

This reference pager preserves physical time causality: archived region fields
are materialized and INTEGRATED during every World step, then repacked. It
never treats a frozen field as a physically valid background approximation.
It is therefore a storage/persistence transition foundation, NOT yet the
multirate background physics/streamed out-of-core world needed for W02.

DORMANT/UNLOADED distinguish policy labels but both keep a compressed in-memory
archive. UNLOADED means *no ndarray owners are resident*; it does not mean
the bytes were removed from RAM or committed to a separate external store.

Regions with ACTIVE and BACKGROUND residency retain their real array owners;
BACKGROUND currently runs the same solver (no unsupported LOD approximation).
The caller must keep at least one resident region to anchor the runtime.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import math
import zlib
from collections.abc import Mapping
from pathlib import Path

from .active_region_runtime import ActiveRegionFieldWorld
from .ecohydrology import SoilWaterGrid
from .field_solvers import HeatField3D
from .fluids import SurfaceWater
from .gas_transport import GasSpeciesField3D

RESIDENT = frozenset(('ACTIVE', 'BACKGROUND'))
PAGED = frozenset(('DORMANT', 'UNLOADED'))
STATES = RESIDENT | PAGED
MAX_RAW_TILE_BYTES = 16_000_000


def _region(key):
    if (not isinstance(key, tuple) or len(key) != 2 or
        any(type(x) is not int or not 0 <= x < 64 for x in key)):
        raise ValueError('region key must be (x,y) integers within 0..63')
    return key


def _serialize_record(record: dict, epoch_s: float) -> dict:
    raw = json.dumps(record, sort_keys=True, separators=(',', ':'),
                     allow_nan=False).encode('utf-8')
    if len(raw) > MAX_RAW_TILE_BYTES:
        raise ValueError('tile too large for in-memory reference archive')
    return dict(codec='zlib-json-v1', epoch_s=float(epoch_s),
                raw_bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
                payload_b64=base64.b64encode(zlib.compress(raw, 6)).decode('ascii'))


def _read_archive(archive: dict, epoch_s: float) -> dict:
    if (not isinstance(archive, dict) or
        set(archive) != {'codec', 'epoch_s', 'raw_bytes', 'sha256', 'payload_b64'} or
        archive['codec'] != 'zlib-json-v1' or
        type(archive['raw_bytes']) is not int or not
        0 < archive['raw_bytes'] <= MAX_RAW_TILE_BYTES or
        not isinstance(archive['sha256'], str) or
        not isinstance(archive['payload_b64'], str) or
        not isinstance(archive['epoch_s'], (float, int)) or
        isinstance(archive['epoch_s'], bool) or
        not math.isfinite(float(archive['epoch_s'])) or
        float(archive['epoch_s']) != epoch_s):
        raise ValueError('invalid or stale region archive metadata')
    try:
        compressed = base64.b64decode(archive['payload_b64'], validate=True)
        decoder = zlib.decompressobj()
        raw = decoder.decompress(compressed, MAX_RAW_TILE_BYTES + 1)
        if (len(raw) != archive['raw_bytes'] or not decoder.eof or
            decoder.unused_data or decoder.unconsumed_tail):
            raise ValueError('oversized or truncated region archive')
        if hashlib.sha256(raw).hexdigest() != archive['sha256']:
            raise ValueError('region archive checksum mismatch')
        decoded = json.loads(raw)
        if not isinstance(decoded, dict) or set(decoded) != {
            'surface', 'soil', 'heat', 'gas'
        }:
            raise ValueError('invalid archived tile inventory schema')
        return decoded
    except (ValueError, TypeError, zlib.error, binascii.Error,
            UnicodeDecodeError, OverflowError) as exc:
        raise ValueError('corrupted region tile archive') from exc


class PagedRegionFieldWorld:
    """Exact-step, lossless residency layer over ActiveRegionFieldWorld."""

    def __init__(self, runtime: ActiveRegionFieldWorld):
        if not isinstance(runtime, ActiveRegionFieldWorld):
            raise ValueError('active region runtime required')
        self.runtime = runtime
        self.modes = {key: 'ACTIVE' for key in runtime.surface_tiles}
        self.archives: dict[tuple[int, int], dict] = {}
        self._validate()

    def _validate(self):
        keys = set(self.runtime.surface_tiles)
        if (not keys or
            keys != set(self.runtime.soil_tiles) or
            keys != set(self.runtime.heat_tiles) or
            (self.runtime.gas_tiles is not None and
             keys != set(self.runtime.gas_tiles))):
            raise ValueError('inconsistent resident field ownership')
        if (keys & set(self.archives) or
            set(self.modes) != keys | set(self.archives) or
            any(_region(k) != k for k in self.modes) or
            any((self.modes[k] in RESIDENT) != (k in keys)
                for k in self.modes)):
            raise ValueError('invalid or duplicate region residency')
        if any(state not in STATES for state in self.modes.values()):
            raise ValueError('unknown regional residency state')
        if not math.isfinite(self.runtime.world.time):
            raise ValueError('invalid World clock')
        for record in self.archives.values():
            _read_archive(record, self.runtime.world.time)

    def _get_record(self, key) -> dict:
        surface = self.runtime.surface_tiles[key]
        return dict(
            surface=dict(depth=surface.depth.tolist(),
                         terrain=surface.terrain.tolist(),
                         dx=surface.dx, flow_coeff=surface.flow_coeff),
            soil=self.runtime.soil_tiles[key].to_dict(),
            heat=self.runtime.heat_tiles[key].to_dict(),
            gas=(None if self.runtime.gas_tiles is None
                 else self.runtime.gas_tiles[key].to_dict()))

    def _park(self, key, new_state):
        if len(self.runtime.surface_tiles) <= 1:
            raise ValueError('at least one resident region must remain')
        archive = _serialize_record(self._get_record(key),
                                    self.runtime.world.time)
        self.archives[key] = archive
        del self.runtime.surface_tiles[key]
        del self.runtime.soil_tiles[key]
        del self.runtime.heat_tiles[key]
        if self.runtime.gas_tiles is not None:
            del self.runtime.gas_tiles[key]
        self.modes[key] = new_state

    def _wake(self, key, new_state):
        record = _read_archive(self.archives[key], self.runtime.world.time)
        s = record['surface']
        surface = SurfaceWater(s['depth'], s['terrain'],
                               s['dx'], s['flow_coeff'])
        soil = SoilWaterGrid.from_dict(record['soil'])
        heat = HeatField3D.from_dict(record['heat'])
        if self.runtime.gas_tiles is None:
            if record['gas'] is not None:
                raise ValueError('archived gas owner disagrees with runtime schema')
            gas = None
        else:
            if record['gas'] is None:
                raise ValueError('archived region missing gas field')
            gas = GasSpeciesField3D.from_dict(record['gas'])
        if (surface.depth.shape != soil.water_m3.shape or
            surface.depth.shape != heat.temperature.shape[:2] or
            not math.isclose(surface.dx, heat.dx, rel_tol=1e-12)):
            raise ValueError('archived regional field shape mismatch')
        if gas is not None and (
            gas.shape != heat.temperature.shape or
            not math.isclose(gas.dx, heat.dx, rel_tol=1e-12)):
            raise ValueError('archived gas region shape mismatch')
        self.runtime.surface_tiles[key] = surface
        self.runtime.soil_tiles[key] = soil
        self.runtime.heat_tiles[key] = heat
        if gas is not None:
            self.runtime.gas_tiles[key] = gas
        del self.archives[key]
        self.modes[key] = new_state

    def transition(self, key: tuple[int, int], state: str):
        """Transition one tile without changing its physical inventory/time."""
        key = _region(key)
        if state not in STATES:
            raise ValueError('invalid region residency target')
        if key not in self.modes:
            raise ValueError('unknown region: creation requires actual field owners')
        current = self.modes[key]
        if current in RESIDENT and state in PAGED:
            self._park(key, state)
        elif current in PAGED and state in RESIDENT:
            self._wake(key, state)
        else:
            self.modes[key] = state

    def _materialize_all(self):
        for key in sorted(self.archives):
            self._wake(key, 'ACTIVE')

    def materialized_snapshot(self) -> dict:
        """Non-mutating full physical snapshot for reference comparison."""
        candidate = type(self).from_dict(self.to_dict())
        candidate._materialize_all()
        return candidate.runtime.to_dict()

    def advance(self, seconds: float, *, physics_step: float = 1./120.) -> dict:
        """Materialize/integrate/rearchive every owner in ONE atomic step.

        Paging saves resident-array memory at rest, not peak stepping memory.
        No inactive region is silently frozen or omitted from flux stencils.
        """
        candidate = type(self).from_dict(self.to_dict())
        desired_modes = dict(candidate.modes)
        candidate._materialize_all()
        report = candidate.runtime.advance(seconds, physics_step=physics_step)
        for key in sorted(desired_modes):
            if desired_modes[key] in PAGED:
                candidate._park(key, desired_modes[key])
            else:
                candidate.modes[key] = desired_modes[key]
        candidate._validate()
        self.runtime = candidate.runtime
        self.modes = candidate.modes
        self.archives = candidate.archives
        return dict(**report, residency={
            'active': sum(v == 'ACTIVE' for v in self.modes.values()),
            'background': sum(v == 'BACKGROUND' for v in self.modes.values()),
            'dormant': sum(v == 'DORMANT' for v in self.modes.values()),
            'unloaded': sum(v == 'UNLOADED' for v in self.modes.values()),
            'paged_raw_tile_bytes': sum(x['raw_bytes'] for x in self.archives.values()),
            'paged_compressed_bytes': sum(
                len(x['payload_b64']) * 3 // 4 for x in self.archives.values()),
            'physics_mode': 'all-region-exact-step-reference'
        })

    def to_dict(self):
        self._validate()
        return dict(version=1, runtime=self.runtime.to_dict(),
                    resident_modes=[
                        dict(x=k[0], y=k[1], mode=self.modes[k])
                        for k in sorted(self.runtime.surface_tiles)],
                    archived_tiles=[
                        dict(x=k[0], y=k[1], mode=self.modes[k],
                             archive=self.archives[k])
                        for k in sorted(self.archives)])

    @classmethod
    def from_dict(cls, document):
        if not isinstance(document, dict) or document.get('version') != 1:
            raise ValueError('unsupported paged regional snapshot version')
        runtime = ActiveRegionFieldWorld.from_dict(document['runtime'])
        result = cls(runtime)
        if (not isinstance(document.get('resident_modes'), list) or
            not isinstance(document.get('archived_tiles'), list)):
            raise ValueError('invalid pager metadata')
        resident = {}
        for item in document['resident_modes']:
            key = _region((item['x'], item['y']))
            if key in resident or item['mode'] not in RESIDENT:
                raise ValueError('invalid resident mode record')
            resident[key] = item['mode']
        if set(resident) != set(runtime.surface_tiles):
            raise ValueError('missing or unexpected resident mode')
        result.modes = resident
        for item in document['archived_tiles']:
            key = _region((item['x'], item['y']))
            if (key in result.modes or item['mode'] not in PAGED):
                raise ValueError('duplicate or invalid paged region')
            result.modes[key] = item['mode']
            result.archives[key] = item['archive']
        result._validate()
        return result

    def save(self, path):
        dest = Path(path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        temp = dest.with_suffix(dest.suffix + '.tmp')
        temp.write_text(json.dumps(self.to_dict(), separators=(',', ':'),
                                   allow_nan=False), encoding='utf-8')
        temp.replace(dest)
        return str(dest)

    @classmethod
    def load(cls, path):
        return cls.from_dict(json.loads(Path(path).read_text(encoding='utf-8')))
