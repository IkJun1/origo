"""Transactional gravity-driven surface-water exchange across active region grids.

Shared faces use the *existing SurfaceWater.step* weir-like reduced flux law,
in SI units and from actual water-surface height (terrain + depth). The
SurfaceWater.depth arrays own all transferred water: no secondary ledger
is seeded or credited. This is not a 3D momentum-conserving free-surface CFD
solver or a hydraulic flood benchmark.
"""
from __future__ import annotations

import math
from collections.abc import Mapping

import numpy as np

from systema.f_fluids.fluids import SurfaceWater
from systema.units import G


def exchange_surface_region_boundaries(
    grids: Mapping[tuple[int, int], SurfaceWater], *,
    duration_s: float, density_kg_m3: float = 1000.,
    trace_faces: bool = False,
) -> dict[str, int | float]:
    """Exchange stored surface-water volumes across 4-neighbor tile interfaces.

    Computes each face once from initial head values, applies donor-limited
    outgoing volumes simultaneously, then commits atomically. Missing neighbors
    are no-flow boundaries. Active tiles must have the same 2D grid shape and
    same physical cell width, so every shared face has matching geometry.

    The caller remains responsible for coupling *local* SurfaceWater.step and
    the soil/atmospheric water cycle to the global time integrator.
    """
    if type(trace_faces) is not bool:
        raise ValueError('trace_faces must be boolean')
    if not isinstance(grids, Mapping) or not grids or len(grids) > 4096:
        raise ValueError('nonempty bounded mapping of surface water regions required')
    if isinstance(duration_s, (bool, np.bool_)):
        raise ValueError('invalid surface boundary duration')
    try:
        dt = float(duration_s)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError('invalid surface boundary duration') from exc
    if not math.isfinite(dt) or dt < 0:
        raise ValueError('surface boundary duration must be finite and nonnegative')

    if isinstance(density_kg_m3, (bool, np.bool_)):
        raise ValueError('surface water density must be positive and finite')
    try:
        density = float(density_kg_m3)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError('surface water density must be positive and finite') from exc
    if not math.isfinite(density) or density <= 0:
        raise ValueError('surface water density must be positive and finite')

    tiles: dict[tuple[int, int], SurfaceWater] = {}
    shape: tuple[int, int] | None = None
    seen_owner_ids = set()
    dx = 0.
    for raw, tile in grids.items():
        if (not isinstance(raw, tuple) or len(raw) != 2 or
            any(isinstance(v, (bool, np.bool_)) or
                not isinstance(v, (int, np.integer)) or not 0 <= v < 64
                for v in raw)):
            raise ValueError('surface region keys must be integer (x,y) in [0,63]')
        key = (int(raw[0]), int(raw[1]))
        if key in tiles or not isinstance(tile, SurfaceWater):
            raise ValueError('duplicate region or non-SurfaceWater owner')
        if id(tile) in seen_owner_ids:
            raise ValueError('one surface-water owner cannot belong to two regions')
        seen_owner_ids.add(id(tile))
        if (tile.depth.ndim != 2 or tile.depth.size == 0 or
            tile.depth.shape != tile.terrain.shape or
            not np.isfinite(tile.depth).all() or
            not np.isfinite(tile.terrain).all() or (tile.depth < 0).any() or
            not math.isfinite(float(tile.dx)) or tile.dx <= 0 or
            not math.isfinite(float(tile.flow_coeff)) or tile.flow_coeff < 0):
            raise ValueError('invalid water depth, terrain, pitch, or flow coefficient')
        if shape is None:
            shape, dx = tile.depth.shape, float(tile.dx)
        if tile.depth.shape != shape or not math.isclose(tile.dx, dx, rel_tol=1e-12):
            raise ValueError('incompatible region surface-water dimensions')
        tiles[key] = tile

    depth = {k: np.array(g.depth, dtype=float, copy=True) for k,g in tiles.items()}
    beds = {k: g.terrain for k,g in tiles.items()}
    initial = math.fsum(float(v.sum()*dx**2) for v in depth.values())
    outflow = {k: np.zeros_like(v) for k,v in depth.items()}
    courant = {k: np.zeros_like(v) for k,v in depth.items()}
    faces = []
    for a in sorted(tiles):
        for b, axis in (((a[0]+1,a[1]), 0), ((a[0],a[1]+1), 1)):
            if b not in tiles:
                continue
            if axis == 0:
                indices = [((shape[0]-1,j), (0,j)) for j in range(shape[1])]
            else:
                indices = [((i,shape[1]-1), (i,0)) for i in range(shape[0])]
            ca,cb = tiles[a].flow_coeff, tiles[b].flow_coeff
            # Harmonic mean is symmetric and vanishes at an impermeable face.
            coeff = (0. if ca == 0 or cb == 0 else
                     2.*min(ca,cb)/(1.+min(ca,cb)/max(ca,cb)))
            for ia, ib in indices:
                head_a = float(beds[a][ia] + depth[a][ia])
                head_b = float(beds[b][ib] + depth[b][ib])
                difference = head_a - head_b
                if not math.isfinite(difference):
                    raise ValueError('surface water head overflow')
                if difference == 0. or coeff == 0. or dt == 0.:
                    continue
                speed = math.sqrt(2.*G*abs(difference))
                # Head-gradient CFL per cell: lambda=Q*dt/(area*delta_head).
                # Sum <= .45 prevents one explicit boundary update from
                # reversing a two-cell water-surface head difference.
                c = coeff * (dt / dx) * speed
                proposed = coeff * dx * speed * abs(difference) * dt
                if not math.isfinite(proposed) or not math.isfinite(c):
                    raise ValueError('surface water face flux overflow')
                courant[a][ia] += c
                courant[b][ib] += c
                if proposed == 0.:
                    continue
                src, si, dst, di = (a, ia, b, ib) if difference > 0 else (b, ib, a, ia)
                outflow[src][si] += proposed
                if not math.isfinite(outflow[src][si]):
                    raise ValueError('surface water outgoing flux overflow')
                faces.append((src, si, dst, di, proposed))
    if any(not np.isfinite(c).all() or (c > .45 + 1e-12).any()
           for c in courant.values()):
        raise ValueError('surface boundary CFL limit exceeded; reduce duration')

    limit = {}
    for k in tiles:
        available = depth[k]*dx**2
        factors = np.ones_like(available)
        np.divide(available, outflow[k], out=factors, where=outflow[k]>0)
        limit[k] = np.minimum(1., factors)

    staged = {k:v.copy() for k,v in depth.items()}
    moved_total = 0.
    directional = {} if trace_faces else None
    clipped = 0
    for src,si,dst,di,proposed in faces:
        scale = float(limit[src][si])
        if scale < 1.:
            clipped += 1
        moved = proposed*scale
        staged[src][si] -= moved/dx**2
        staged[dst][di] += moved/dx**2
        moved_total += moved
        if trace_faces and moved > 0:
            directional.setdefault((src,dst),[]).append(moved)

    final = math.fsum(float(v.sum()*dx**2) for v in staged.values())
    def potential_energy(depths):
        # Reference gravitational potential of a shallow, hydrostatic
        # column: rho*g*area*(bed*h + h**2/2). No kinetic energy owner here.
        return math.fsum(float((density*G*dx**2*
                   (beds[k]*h + .5*h*h)).sum())
                         for k,h in depths.items())
    potential_before = potential_energy(depth)
    potential_after = potential_energy(staged)
    if (any(not np.isfinite(v).all() or (v < -1e-12).any()
            for v in staged.values()) or not math.isfinite(final) or
            not math.isclose(initial,final,rel_tol=2e-12,abs_tol=1e-11) or
            not math.isfinite(potential_before) or
            not math.isfinite(potential_after)):
        raise ArithmeticError('surface boundary volume conservation failed')
    # Gravity-driven overland routing without external forcing must not
    # spontaneously increase gravitational potential. Lost potential is
    # DIAGNOSTIC dissipation, not credited to a thermal energy owner.
    if potential_after - potential_before > max(1e-7,
            1e-12*max(abs(potential_before),abs(potential_after))):
        raise ArithmeticError('surface boundary gravitational energy increased')
    for k,tile in tiles.items():
        tile.depth = staged[k]
    report=dict(transferred_m3=moved_total, active_faces=len(faces),
                donor_limited_faces=clipped, total_before_m3=initial,
                total_after_m3=final,
                potential_before_j=potential_before,
                potential_after_j=potential_after,
                unresolved_gravitational_dissipation_j=max(0.,potential_before-potential_after))
    if trace_faces:
        report['face_transfers']=[
            dict(source_region=list(src),target_region=list(dst),
                 quantity=math.fsum(directional[(src,dst)]),unit='m3')
            for src,dst in sorted(directional)]
    return report
