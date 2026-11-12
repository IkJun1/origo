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

import numpy as np


from systema.w_world.active_region_runtime import ActiveRegionFieldWorld
from systema.g_ecology.ecohydrology import SoilWaterGrid
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.fluids import SurfaceWater
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.t_thermal.surface_vapor_phase import MOLAR_MASS_H2O_KG_MOL,LIQUID_WATER_DENSITY_KG_M3,LATENT_HEAT_J_MOL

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

    def _occupied_body_regions(self) -> set[tuple[int,int]]:
        """Find registered regions containing authoritative CPU rigid bodies."""
        present=set()
        for body in self.runtime.world.mechanics.bodies.values():
            key=self.runtime.world.chunk_of(body.position)
            if key in self.modes:
                present.add(key)
        return present

    def transition(self, key: tuple[int, int], state: str):
        """Transition one tile without changing its physical inventory/time."""
        key = _region(key)
        if state not in STATES:
            raise ValueError('invalid region residency target')
        if key not in self.modes:
            raise ValueError('unknown region: creation requires actual field owners')
        if state in PAGED and key in self._occupied_body_regions():
            raise ValueError('an occupied physical body region must remain resident')
        current = self.modes[key]
        if current in RESIDENT and state in PAGED:
            self._park(key, state)
        elif current in PAGED and state in RESIDENT:
            self._wake(key, state)
        else:
            self.modes[key] = state

    def _peek_owners(self, key):
        """Read one archived tile temporarily; do not install it as an owner."""
        if key not in self.archives:
            return (self.runtime.surface_tiles[key],
                    self.runtime.soil_tiles[key],
                    self.runtime.heat_tiles[key],
                    None if self.runtime.gas_tiles is None
                    else self.runtime.gas_tiles[key])
        record=_read_archive(self.archives[key],self.runtime.world.time)
        s=record['surface']
        surface=SurfaceWater(s['depth'],s['terrain'],s['dx'],s['flow_coeff'])
        soil=SoilWaterGrid.from_dict(record['soil'])
        heat=HeatField3D.from_dict(record['heat'])
        gas=(None if record['gas'] is None
             else GasSpeciesField3D.from_dict(record['gas']))
        return (surface,soil,heat,gas)

    def _closed_inventory(self, *, include_phase: bool = False):
        """Audit every resident *and archived* authoritative owner.

        Old water/heat/species schema remains IDENTICAL by default. For
        opt-in liquid↔H2O vapor exchange, also audit physically conserved
        water-equivalent volume and sensible-plus-latent Joules instead
        of incorrectly insisting each phase inventory stay unchanged.
        """
        water=[]
        sensible=[]
        gas_moles={}
        for key in sorted(self.modes):
            surface,soil,heat,gas=self._peek_owners(key)
            water.append(surface.volume_m3+soil.stored_water_m3+
                         soil.atmospheric_water_m3)
            sensible.append(heat.energy_j)
            if gas is not None:
                for species in gas.concentrations:
                    gas_moles.setdefault(species,[]).append(gas.total_moles(species))
        result=dict(water_m3=math.fsum(water),heat_j=math.fsum(sensible),
                    gas_moles={k:math.fsum(v) for k,v in sorted(gas_moles.items())})
        if include_phase:
            mol=result['gas_moles'].get('H2O',0.)
            result['total_water_equivalent_m3']=(
                result['water_m3']+
                mol*MOLAR_MASS_H2O_KG_MOL/LIQUID_WATER_DENSITY_KG_M3)
            result['sensible_plus_latent_j']=(
                result['heat_j']+mol*LATENT_HEAT_J_MOL)
        return result

    def _zero_face_candidates(self, seconds):
        """Find archived tiles whose physical boundary flux cannot be omitted.

        Strict equality is conservative: uncertain faces are always simulated.
        No false 'zero' from absent species, gravity-head variations, varying
        pore capacities, variable thermal capacity or non-matching 3D grids.
        Local-in-tile PDE transport is NOT implemented in this runtime.
        """
        if (isinstance(seconds,bool) or not isinstance(seconds,(int,float)) or
            not math.isfinite(seconds) or seconds < 0):
            return set(self.archives)
        first=None
        # Verify uniform global geometry and a conservative stability bound.
        # When any face can be unstable EVEN at equal concentrations, decline
        # culling so the original full solver executes its native CFL rejection.
        for key in sorted(self.modes):
            s,w,h,g=self._peek_owners(key)
            signature=(s.depth.shape,float(s.dx),h.temperature.shape,
                       float(h.dx),None if g is None else g.shape)
            if first is None:
                first=signature
            if signature != first or w.water_m3.shape != s.depth.shape:
                return set(self.archives)
            dx=s.dx
            if (not np.isfinite(s.depth).all() or
                not np.isfinite(s.terrain).all() or
                (s.depth<0).any() or
                not math.isfinite(float(s.flow_coeff)) or s.flow_coeff<0 or
                not math.isfinite(float(dx)) or dx<=0 or
                not np.isfinite(w.water_m3).all() or
                not np.isfinite(w.capacity_m3).all() or
                not np.isfinite(h.temperature).all() or
                (g is not None and any(not np.isfinite(v).all()
                                       for v in g.concentrations.values()))):
                return set(self.archives)
            if (2.*w.hydraulic_diffusivity_m2_s*seconds/dx**2 > .9 or
                (g is not None and 2.*g.diffusion_m2_s*seconds/dx**2 > .9) or
                2.*float(np.max(h.conductivity))*dx*seconds /
                float(np.min(h.capacity)) > .95):
                return set(self.archives)

        required=set()
        for a in sorted(self.modes):
            for b,axis in (((a[0]+1,a[1]),0),((a[0],a[1]+1),1)):
                if b not in self.modes or not (a in self.archives or b in self.archives):
                    continue
                sa,wa,ha,ga=self._peek_owners(a)
                sb,wb,hb,gb=self._peek_owners(b)
                shape=sa.depth.shape
                hshape=ha.temperature.shape
                if axis==0:
                    ia=(shape[0]-1,slice(None))
                    ib=(0,slice(None))
                    ja=(hshape[0]-1,slice(None),slice(None))
                    jb=(0,slice(None),slice(None))
                else:
                    ia=(slice(None),shape[1]-1)
                    ib=(slice(None),0)
                    ja=(slice(None),hshape[1]-1,slice(None))
                    jb=(slice(None),0,slice(None))
                # Each model uses an explicit function of its own initial
                # face gradient. If ALL are *exactly* zero, its face flux is
                # provably zero for this specific time step.
                no_flux=(
                    np.array_equal(
                        sa.terrain[ia]+sa.depth[ia],
                        sb.terrain[ib]+sb.depth[ib]) and
                    np.array_equal(
                        wa.water_m3[ia]/wa.capacity_m3[ia],
                        wb.water_m3[ib]/wb.capacity_m3[ib]) and
                    np.array_equal(ha.temperature[ja],hb.temperature[jb])
                )
                if no_flux and (ga is not None or gb is not None):
                    if ga is None or gb is None:
                        no_flux=False
                    else:
                        names=set(ga.concentrations)|set(gb.concentrations)
                        for name in names:
                            va=ga.concentrations.get(name)
                            vb=gb.concentrations.get(name)
                            ca=np.zeros_like(ha.temperature[ja]) if va is None else va[ja]
                            cb=np.zeros_like(hb.temperature[jb]) if vb is None else vb[jb]
                            if not np.array_equal(ca,cb):
                                no_flux=False
                                break
                if not no_flux:
                    required.update(k for k in (a,b) if k in self.archives)
        return required

    def set_focus_residency(
        self, observer_positions_m, *, active_radius_chunks=0,
        background_radius_chunks=1, dormant_radius_chunks=3,
        protect_physical_bodies=True,
    ) -> dict:
        """Atomically recompute storage modes around 3D observer positions.

        Chebyshev chunk distances are on the shared 128m World grid. An
        already-registered World rigid body always protects its region from
        being paged (when that region has active field owners). This method
        moves physical inventories without advancing World.time; no region
        is implicitly created and no physics is skipped during advance().
        """
        if not isinstance(observer_positions_m,(tuple,list)) or not observer_positions_m:
            raise ValueError('one or more 3D observer positions are required')
        radii=(active_radius_chunks,background_radius_chunks,
               dormant_radius_chunks)
        if (any(type(r) is not int or not 0<=r<64 for r in radii)
            or not radii[0]<=radii[1]<=radii[2]):
            raise ValueError('invalid residency radius ordering/budget')
        if type(protect_physical_bodies) is not bool:
            raise ValueError('physical body protection must be bool')
        centers=[]
        for point in observer_positions_m:
            if (not isinstance(point,(tuple,list,np.ndarray)) or len(point)!=3 or
                any(not isinstance(n,(int,float,np.integer,np.floating)) or
                    isinstance(n,(bool,np.bool_)) or not math.isfinite(float(n))
                    for n in point)):
                raise ValueError('observer coordinates must be finite 3D metres')
            centers.append(self.runtime.world.chunk_of(point))
        protected=set()
        if protect_physical_bodies:
            for body in self.runtime.world.mechanics.bodies.values():
                region=self.runtime.world.chunk_of(body.position)
                if region in self.modes:
                    protected.add(region)
        desired={}
        for key in sorted(self.modes):
            distance=min(max(abs(key[0]-cx),abs(key[1]-cy))
                         for cx,cy in centers)
            if key in protected or distance<=active_radius_chunks:
                target='ACTIVE'
            elif distance<=background_radius_chunks:
                target='BACKGROUND'
            elif distance<=dormant_radius_chunks:
                target='DORMANT'
            else:
                target='UNLOADED'
            desired[key]=target
        if not any(v in RESIDENT for v in desired.values()):
            raise ValueError('no registered field region within observer residency radii')
        candidate=type(self).from_dict(self.to_dict())
        # Wake new residents before archiving old ones so the last-resident
        # safeguard never forces an unsafe transient empty runtime.
        for key in sorted(desired):
            if desired[key] in RESIDENT and candidate.modes[key] in PAGED:
                candidate._wake(key,desired[key])
        for key in sorted(desired):
            if desired[key] in PAGED and candidate.modes[key] in RESIDENT:
                candidate._park(key,desired[key])
        for key in sorted(desired):
            candidate.modes[key]=desired[key]
        candidate._validate()
        self.runtime=candidate.runtime
        self.modes=candidate.modes
        self.archives=candidate.archives
        return dict(world_time_s=self.runtime.world.time,
                    observer_region_centers=[list(p) for p in centers],
                    protected_body_regions=[list(p) for p in sorted(protected)],
                    active=sum(v=='ACTIVE' for v in desired.values()),
                    background=sum(v=='BACKGROUND' for v in desired.values()),
                    dormant=sum(v=='DORMANT' for v in desired.values()),
                    unloaded=sum(v=='UNLOADED' for v in desired.values()),
                    physical_state_changed=False)

    def _materialize_all(self):
        for key in sorted(self.archives):
            self._wake(key, 'ACTIVE')

    def materialized_snapshot(self) -> dict:
        """Non-mutating full physical snapshot for reference comparison."""
        candidate = type(self).from_dict(self.to_dict())
        candidate._materialize_all()
        return candidate.runtime.to_dict()

    def advance(self, seconds: float, *, physics_step: float = 1./120.,
                cull_zero_flux: bool = False,
                local_transport: bool = False,
                adaptive_boundary: bool = False,
                max_boundary_substeps: int = 128,
                trace_face_ledger: bool = False,
                gas_heat_advection: bool = False,
                thermal_buoyancy: bool = False,
                buoyancy_reference_k: float = 300.,
                wind_heat_exchange: bool = False,
                wind_heat_reference_k: float = 300.,
                radiative_heat_exchange: bool = False,
                water_vapor_phase: bool = False,
                phase_relaxation_s_inv: float = .5) -> dict:
        """Atomically integrate all potentially changing regional inventories.

        By default materialize every archived tile and reproduce the original
        all-resident reference. With cull_zero_flux=True only, omit an archived
        tile for THIS step when every modeled neighboring face has exactly
        zero initial flux. We conservatively refuse culling if the global
        stability preflight is uncertain. Culling does not approximate physics.
        The cold-array memory saving is real; peak step memory can still grow.
        """
        if type(cull_zero_flux) is not bool:
            raise ValueError('zero-face culling option must be bool')
        if (type(local_transport) is not bool or
            type(adaptive_boundary) is not bool or
            type(trace_face_ledger) is not bool or
            type(gas_heat_advection) is not bool or
            type(thermal_buoyancy) is not bool or
            type(wind_heat_exchange) is not bool or
            type(radiative_heat_exchange) is not bool or
            type(water_vapor_phase) is not bool):
            raise ValueError('transport, trace and adaptive boundary switches must be bool')
        if cull_zero_flux and water_vapor_phase:
            raise ValueError('phase changes cannot be skipped by zero-face culling')
        if cull_zero_flux and gas_heat_advection:
            raise ValueError('gas heat advection is incompatible with zero-face culling')
        if cull_zero_flux and self.runtime.wind_faces:
            raise ValueError('wind boundary forcing is incompatible with zero-face culling')
        if cull_zero_flux and radiative_heat_exchange:
            raise ValueError('radiative links are incompatible with zero-face culling')
        if cull_zero_flux and adaptive_boundary:
            # Initial zero-gradient proof cannot certify that the archived
            # interface stays zero throughout multiple adaptive substeps.
            raise ValueError('adaptive boundary stepping is incompatible with zero-face culling')
        if local_transport and cull_zero_flux:
            # Local cell evolution may generate boundary gradients even when
            # the initial inter-region flux is zero. No proof of safe
            # half-step culling currently exists, so reject this pairing.
            raise ValueError('zero-face culling is incompatible with local transport')
        candidate = type(self).from_dict(self.to_dict())
        desired_modes = dict(candidate.modes)
        before = candidate._closed_inventory(include_phase=water_vapor_phase)
        # CPU rigid bodies are active physical owners even if an old snapshot
        # or explicit policy placed their field tile in compressed storage.
        # Wake those tiles before optional zero-interface flux culling.
        for key in sorted(candidate._occupied_body_regions()):
            desired_modes[key]='ACTIVE'
            if key in candidate.archives:
                candidate._wake(key,'ACTIVE')
        if cull_zero_flux:
            needs = candidate._zero_face_candidates(seconds)
            for key in sorted(needs):
                candidate._wake(key, 'ACTIVE')
            culled = len(candidate.archives)
        else:
            candidate._materialize_all()
            culled = 0
        report = candidate.runtime.advance(
            seconds, physics_step=physics_step,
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
        # A body may cross a 128 m region boundary *during* this physics
        # step. The destination becomes resident before fields are repacked.
        protected_after=candidate._occupied_body_regions()
        for key in sorted(protected_after):
            desired_modes[key]='ACTIVE'
            if key in candidate.archives:
                candidate._wake(key,'ACTIVE')
        # Count only regions whose physics was truly omitted *this step*,
        # not regions which were computed and repacked afterwards.
        if cull_zero_flux:
            culled=len(candidate.archives)
        for key in sorted(desired_modes):
            if desired_modes[key] in PAGED:
                if key in candidate.archives:
                    # Proven zero exchanges: the *physical* record is
                    # unchanged; only its authoritative snapshot epoch moves.
                    candidate.archives[key]['epoch_s']=candidate.runtime.world.time
                else:
                    candidate._park(key, desired_modes[key])
            else:
                candidate.modes[key] = desired_modes[key]
        candidate._validate()
        after = candidate._closed_inventory(include_phase=water_vapor_phase)
        if ((not water_vapor_phase and
             (not math.isclose(before['water_m3'],after['water_m3'],
                               rel_tol=2e-12,abs_tol=1e-11) or
              not math.isclose(before['heat_j'],after['heat_j'],
                               rel_tol=2e-12,abs_tol=1e-9))) or
            (water_vapor_phase and
             (not math.isclose(
                 before['total_water_equivalent_m3'],
                 after['total_water_equivalent_m3'],
                 rel_tol=2e-12,abs_tol=1e-11) or
              not math.isclose(
                 before['sensible_plus_latent_j'],
                 after['sensible_plus_latent_j'],
                 rel_tol=2e-12,abs_tol=1e-8))) or
            before['gas_moles'].keys()!=after['gas_moles'].keys() or
            any(not math.isclose(before['gas_moles'][name],
                                 after['gas_moles'][name],
                                 rel_tol=2e-12,abs_tol=1e-11)
                for name in before['gas_moles']
                if not (water_vapor_phase and name=='H2O'))):
            raise ArithmeticError('paged global closed boundary budget failed')
        self.runtime = candidate.runtime
        self.modes = candidate.modes
        self.archives = candidate.archives
        return dict(**report, global_closed_budget_before=before,
                    global_closed_budget_after=after,
                    residency={
            'active': sum(v == 'ACTIVE' for v in self.modes.values()),
            'background': sum(v == 'BACKGROUND' for v in self.modes.values()),
            'dormant': sum(v == 'DORMANT' for v in self.modes.values()),
            'unloaded': sum(v == 'UNLOADED' for v in self.modes.values()),
            'paged_raw_tile_bytes': sum(x['raw_bytes'] for x in self.archives.values()),
            'paged_compressed_bytes': sum(
                len(x['payload_b64']) * 3 // 4 for x in self.archives.values()),
            'zero_flux_culled_tiles': culled,
            'body_protected_regions':[list(key) for key in sorted(protected_after)],
            'boundary_report_scope': 'materialized-region-subset' if culled else
                                     'all-regions',
            'physics_mode': ('all-region-local-and-boundary-reference'
                             if local_transport else
                             'proven-zero-face-flux-culling' if cull_zero_flux
                             else 'all-region-exact-step-reference')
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
