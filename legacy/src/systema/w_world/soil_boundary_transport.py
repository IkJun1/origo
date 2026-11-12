"""Atomic cross-region soil-water face transport for authoritative SoilWaterGrid owners.

This is a conservative 2D horizontal *saturation-gradient* reference using
the same physical model as SoilWaterGrid.lateral_diffusion. It is NOT a Darcy
or Richards groundwater pressure solver. The flux belongs to the real soil
grid water_m3 arrays; no duplicate "water_m3" is added to RegionalFluxLedger.

Only explicitly provided neighboring active regions exchange water. Missing
neighbors form closed boundaries. All faces use one snapshot and commit only
after validating the complete transaction.
"""
from __future__ import annotations

import math
from collections.abc import Mapping

import numpy as np

from systema.g_ecology.ecohydrology import SoilWaterGrid


def _finite(value: object, label: str, *, zero_ok: bool = False) -> float:
    if isinstance(value, (bool, np.bool_)):
        raise ValueError(f'{label} must be finite physical quantity')
    try:
        v = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f'{label} must be finite physical quantity') from exc
    if not math.isfinite(v) or v < 0 or (not zero_ok and v == 0):
        raise ValueError(f'{label} must be finite and positive')
    return v


def _key(value: object) -> tuple[int, int]:
    if (not isinstance(value, tuple) or len(value) != 2 or
            any(isinstance(x, (bool, np.bool_)) or
                not isinstance(x, (int, np.integer)) or not 0 <= x < 64
                for x in value)):
        raise ValueError('soil region must be (x,y) within [0,63]')
    return tuple(int(x) for x in value)


def exchange_soil_region_boundaries(
    grids: Mapping[tuple[int, int], SoilWaterGrid],
    *, cell_pitch_m: float, duration_s: float,
    trace_faces: bool = False,
) -> dict[str, float | int]:
    """Conservative synchronous exchange between existing active soil regions.

    Across a face, q[m3] = (D_harmonic dt/dx^2) * min(pore_capacity[m3]) *
    (saturation_left - saturation_right). D is in m2/s, dx is cell pitch
    in metres. A source cannot lose more water than it owns; a target cannot
    exceed pore capacity. Physical interface lengths must match exactly,
    and all grids have the same cell pitch supplied by the caller.

    Maximum local boundary Courant sum is 0.9; split longer durations into
    explicit substeps in the *caller*, respecting the global World clock.
    Grids remain unchanged on invalid inputs, overflow or instability.
    Neither atmosphere nor vegetation nor regional scalar groundwater_m
    is changed: those reservoirs have separate owners.
    """
    if type(trace_faces) is not bool:
        raise ValueError('trace_faces must be boolean')
    if not isinstance(grids, Mapping) or not grids:
        raise ValueError('nonempty soil region mapping required')
    pitch = _finite(cell_pitch_m, 'cell pitch')
    dt = _finite(duration_s, 'duration', zero_ok=True)
    if len(grids) > 4096:
        raise ValueError('too many soil regions')
    owners: dict[tuple[int, int], SoilWaterGrid] = {}
    shared_shape = None
    seen_owner_ids = set()
    for raw_key, grid in grids.items():
        key = _key(raw_key)
        if key in owners:
            raise ValueError('duplicate soil region key')
        if not isinstance(grid, SoilWaterGrid):
            raise ValueError('each region must own SoilWaterGrid')
        if id(grid) in seen_owner_ids:
            raise ValueError('one soil grid cannot be owned by multiple regions')
        seen_owner_ids.add(id(grid))
        if shared_shape is None:
            shared_shape = grid.water_m3.shape
        elif grid.water_m3.shape != shared_shape:
            raise ValueError('mismatched physical soil region extent/resolution')
        if (not np.isfinite(grid.water_m3).all() or
                not np.isfinite(grid.capacity_m3).all() or
                (grid.water_m3 < 0).any() or (grid.capacity_m3 <= 0).any() or
                (grid.water_m3 > grid.capacity_m3).any()):
            raise ValueError('invalid soil water / pore capacity')
        owners[key] = grid

    old = {k: np.array(g.water_m3, dtype=np.float64, copy=True)
           for k, g in owners.items()}
    cap = {k: g.capacity_m3 for k, g in owners.items()}
    outgoing = {k: np.zeros_like(w) for k, w in old.items()}
    incoming = {k: np.zeros_like(w) for k, w in old.items()}
    degree = {k: np.zeros_like(w) for k, w in old.items()}

    # Every undirected boundary is visited exactly once regardless of input
    # insertion order. The corresponding faces share the same physical pitch.
    faces = []
    for a in sorted(owners):
        ga = owners[a]
        for b, direction in (((a[0] + 1, a[1]), 0),
                             ((a[0], a[1] + 1), 1)):
            if b not in owners:
                continue
            gb = owners[b]
            if direction == 0:
                if old[a].shape[1] != old[b].shape[1]:
                    raise ValueError('mismatched shared soil edge length')
                indices = [((old[a].shape[0] - 1, j), (0, j))
                           for j in range(old[a].shape[1])]
            else:
                if old[a].shape[0] != old[b].shape[0]:
                    raise ValueError('mismatched shared soil edge length')
                indices = [((i, old[a].shape[1] - 1), (i, 0))
                           for i in range(old[a].shape[0])]
            da = ga.hydraulic_diffusivity_m2_s
            db = gb.hydraulic_diffusivity_m2_s
            diffusivity = (0. if da == 0 or db == 0 else
                           2. * min(da, db) / (1. + min(da, db) / max(da, db)))
            strength = (diffusivity / pitch) * (dt / pitch)
            if not math.isfinite(strength):
                raise ValueError('soil boundary transport coefficient overflow')
            for ia, ib in indices:
                degree[a][ia] += strength
                degree[b][ib] += strength
                if not math.isfinite(degree[a][ia]) or not math.isfinite(degree[b][ib]):
                    raise ValueError('soil boundary Courant overflow')
                if strength == 0:
                    continue
                delta = (old[a][ia] / cap[a][ia] -
                         old[b][ib] / cap[b][ib])
                amount = strength * min(cap[a][ia], cap[b][ib]) * abs(delta)
                if not math.isfinite(amount):
                    raise ValueError('soil boundary volume overflow')
                if amount == 0.:
                    continue
                if delta > 0:
                    src, si, dst, di = a, ia, b, ib
                else:
                    src, si, dst, di = b, ib, a, ia
                outgoing[src][si] += amount
                incoming[dst][di] += amount
                if not math.isfinite(outgoing[src][si]) or not math.isfinite(incoming[dst][di]):
                    raise ValueError('soil boundary outgoing/incoming overflow')
                faces.append((src, si, dst, di, amount))

    if any((v > .9 + 1e-12).any() for v in degree.values()):
        raise ValueError('soil boundary CFL limit exceeded; reduce duration')

    # Face scaling considers ALL simultaneous donors and receivers. It avoids
    # initial-state overdraw and pore overfill without creating or losing mass.
    source_factor = {}
    target_factor = {}
    for k in owners:
        d = np.ones_like(old[k])
        t = np.ones_like(old[k])
        np.divide(old[k], outgoing[k], out=d, where=outgoing[k] > 0)
        np.divide(cap[k] - old[k], incoming[k], out=t,
                  where=incoming[k] > 0)
        source_factor[k] = np.minimum(1., d)
        target_factor[k] = np.minimum(1., np.maximum(0., t))

    staged = {k: v.copy() for k, v in old.items()}
    total_flow = 0.
    directional = {} if trace_faces else None
    limited = 0
    for src, si, dst, di, raw in faces:
        scale = min(float(source_factor[src][si]), float(target_factor[dst][di]))
        if scale < 1.:
            limited += 1
        moved = raw * scale
        staged[src][si] -= moved
        staged[dst][di] += moved
        total_flow += moved
        if trace_faces and moved > 0:
            directional.setdefault((src,dst),[]).append(moved)

    initial = math.fsum(float(v.sum()) for v in old.values())
    final = math.fsum(float(v.sum()) for v in staged.values())
    if (any(not np.isfinite(v).all() or
            (v < -1e-12).any() or (v > cap[k] + 1e-12).any()
            for k, v in staged.items()) or
            not math.isfinite(final) or
            not math.isclose(initial, final, rel_tol=2e-12, abs_tol=1e-11)):
        raise ArithmeticError('soil boundary mass or finite-capacity invariant violated')
    for k, grid in owners.items():
        grid.water_m3 = staged[k]
    report=dict(transferred_m3=total_flow, active_faces=len(faces),
                limited_faces=limited, total_before_m3=initial,
                total_after_m3=final)
    if trace_faces:
        report['face_transfers']=[
            dict(source_region=list(src),target_region=list(dst),
                 quantity=math.fsum(directional[(src,dst)]),unit='m3')
            for src,dst in sorted(directional)]
    return report
