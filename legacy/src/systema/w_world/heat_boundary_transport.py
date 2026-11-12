"""Conservative cross-region conduction between owned 3D heat fields (W04/T01).

Real HeatField3D.temperature, density, cp and conductivity arrays provide the
face temperatures, cell heat capacities and materials. There is no copied
shadow energy ledger: delta Joules are paired at the two adjacent real
cells, then committed atomically after conservation and stability checks.

This models *conduction only*, not enthalpy advection, radiation, latent
heat, chemistry or native thermo-mechanical fluid structure coupling.
"""
from __future__ import annotations

import math
from collections.abc import Mapping

import numpy as np

from systema.t_thermal.heat_field import HeatField3D


def exchange_heat_region_boundaries(
    grids: Mapping[tuple[int, int], HeatField3D],
    *, duration_s: float, trace_faces: bool = False,
) -> dict[str, int | float]:
    """Conserve sensible heat across faces of 3D active-region heat grids.

    Q_face[J] = k_harmonic [W/(m K)] * dx[m] * dt[s] * (T_a-T_b)[K].
    The shared interface area is dx² and center-to-center distance dx.
    Both neighboring cells must share resolution and physical boundary shape.

    Explicit monotonic energy update uses dt*sum(G_face)/C_cell <= .95.
    Noncontiguous region keys impose insulating/no-flux boundaries.
    Failure never modifies any heat-field owner.
    """
    if type(trace_faces) is not bool:
        raise ValueError('trace_faces must be boolean')
    if not isinstance(grids, Mapping) or not grids or len(grids) > 4096:
        raise ValueError('nonempty bounded 3D heat tile mapping required')
    if isinstance(duration_s, (bool, np.bool_)):
        raise ValueError('heat boundary duration must be finite and nonnegative')
    try:
        dt = float(duration_s)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError('heat boundary duration must be finite and nonnegative') from exc
    if not math.isfinite(dt) or dt < 0:
        raise ValueError('heat boundary duration must be finite and nonnegative')

    owners: dict[tuple[int,int], HeatField3D] = {}
    seen: set[int] = set()
    shape = None
    dx = None
    for raw, field in grids.items():
        if (not isinstance(raw,tuple) or len(raw)!=2 or
            any(isinstance(x,(bool,np.bool_)) or
                not isinstance(x,(int,np.integer)) or not 0<=x<64 for x in raw)):
            raise ValueError('heat region key must be (x,y) in [0,63]')
        key=(int(raw[0]),int(raw[1]))
        if not isinstance(field,HeatField3D):
            raise ValueError('heat tile must own HeatField3D')
        if key in owners or id(field) in seen:
            raise ValueError('duplicate heat field region or owner')
        seen.add(id(field))
        if (field.temperature.ndim!=3 or not field.temperature.size or
            any(a.shape != field.temperature.shape or not np.isfinite(a).all()
                for a in (field.temperature,field.density,field.cp,field.conductivity)) or
            (field.temperature <= 0).any() or (field.density <= 0).any() or
            (field.cp <= 0).any() or (field.conductivity <= 0).any() or
            not math.isfinite(float(field.dx)) or field.dx <= 0):
            raise ValueError('invalid heat field geometry or physical material state')
        if shape is None:
            shape=field.temperature.shape
            dx=float(field.dx)
        if shape!=field.temperature.shape or not math.isclose(field.dx,dx,rel_tol=1e-12):
            raise ValueError('incompatible heat tile pitch/shape')
        owners[key]=field

    assert dx is not None and shape is not None
    temps={k:g.temperature.copy() for k,g in owners.items()}
    cap={k:g.capacity for k,g in owners.items()}
    if any(not np.isfinite(v).all() or (v<=0).any() for v in cap.values()):
        raise ValueError('nonfinite heat capacity per 3D cell')
    thermal_delta={k:np.zeros_like(t) for k,t in temps.items()}
    conductance_sum={k:np.zeros_like(t) for k,t in temps.items()}
    faces=0
    energy_moved_j=0.
    directional={} if trace_faces else None
    for a in sorted(owners):
        for b,axis in (((a[0]+1,a[1]),0), ((a[0],a[1]+1),1)):
            if b not in owners:
                continue
            if axis==0:
                aa=(shape[0]-1,slice(None),slice(None))
                bb=(0,slice(None),slice(None))
            else:
                aa=(slice(None),shape[1]-1,slice(None))
                bb=(slice(None),0,slice(None))
            ka=owners[a].conductivity[aa]
            kb=owners[b].conductivity[bb]
            # Stable harmonic mean of positive conductivities.
            low=np.minimum(ka,kb)
            high=np.maximum(ka,kb)
            conductivity=2.*low/(1.+low/high)
            conductance=conductivity*dx
            if not np.isfinite(conductance).all():
                raise ValueError('heat face conductance overflow')
            conductance_sum[a][aa]+=conductance*dt
            conductance_sum[b][bb]+=conductance*dt
            if (not np.isfinite(conductance_sum[a][aa]).all() or
                not np.isfinite(conductance_sum[b][bb]).all()):
                raise ValueError('heat boundary Courant overflow')
            q=conductance*dt*(temps[a][aa]-temps[b][bb])
            if not np.isfinite(q).all():
                raise ValueError('heat boundary transfer overflow')
            thermal_delta[a][aa]-=q
            thermal_delta[b][bb]+=q
            energy_moved_j+=float(np.abs(q).sum())
            if trace_faces:
                forward=float(np.maximum(q,0.).sum())
                backward=float(np.maximum(-q,0.).sum())
                if forward>0:
                    directional.setdefault((a,b),[]).append(forward)
                if backward>0:
                    directional.setdefault((b,a),[]).append(backward)
            faces+=int(q.size)

    if any((conductance_sum[k]/cap[k]>.95+1e-12).any() for k in owners):
        raise ValueError('heat boundary explicit CFL limit exceeded')
    initial=math.fsum(float((temps[k]*cap[k]).sum()) for k in owners)
    staged={k:temps[k]+thermal_delta[k]/cap[k] for k in owners}
    final=math.fsum(float((staged[k]*cap[k]).sum()) for k in owners)
    if (not math.isfinite(initial) or not math.isfinite(final) or
        not math.isfinite(energy_moved_j) or
        any(not np.isfinite(t).all() or (t<=0).any()
            for t in staged.values()) or
        not math.isclose(initial,final,rel_tol=2e-12,abs_tol=1e-9)):
        raise ArithmeticError('3D heat boundary conservation / positive temperature failed')
    for k,field in owners.items():
        field.temperature=staged[k]
    report=dict(energy_transferred_j=energy_moved_j, active_faces=faces,
                total_before_j=initial,total_after_j=final)
    if trace_faces:
        report['face_transfers']=[
            dict(source_region=list(src),target_region=list(dst),
                 quantity=math.fsum(directional[(src,dst)]),unit='J')
            for src,dst in sorted(directional)]
    return report
