"""Energy-conservative wind-speed-dependent 3D regional heat exchange.

This is an EXPLICIT REDUCED-ORDER interfacial *eddy-mixing* closure,
not advective enthalpy flux of a resolved moving air mass. Real, existing
HeatField3D cells exchange paired Joules proportional to |wind velocity|,
temperature difference, and a shared homogeneous rho*cp. A uniform
temperature must stay uniform even when local air continuity is unresolved.

Q_face [J] = (dt * |u_n| / dx) * C_cell * (T_A - T_B)
where C_cell [J/K] = rho*cp*dx**3.

Both field owners are updated only after strict physical stability, energy,
temperature and directed per-region stock-change checks. The prescribed
wind is validated by the same region/Z-layer volume balance used for gases.
"""
from __future__ import annotations

from collections.abc import Mapping
import math

import numpy as np

from .field_solvers import HeatField3D
from .gas_transport import GasSpeciesField3D
from .inter_region_wind import RegionalWindFace,validate_wind_network


def exchange_wind_heat_region_boundaries(
    heat_grids: Mapping[tuple[int,int],HeatField3D],
    faces: tuple[RegionalWindFace,...] | list[RegionalWindFace],
    *,duration_s:float,trace_faces:bool=False,
    gas_grids: Mapping[tuple[int,int],GasSpeciesField3D] | None = None,
) -> dict:
    """Apply CFL-bounded, conservative heat *mixing*, not enthalpy advection.

    The upwind gas/species solver is separate and owns the molecule ledger.
    This solver owns only the existing HeatField3D Joule inventory. Domain
    restriction: one uniform volumetric heat capacity for all mixed cells.
    """
    if type(trace_faces) is not bool:
        raise ValueError('wind heat trace_faces must be boolean')
    if isinstance(duration_s,(bool,np.bool_)):
        raise ValueError('wind heat duration must be finite nonnegative')
    try:
        dt=float(duration_s)
    except (TypeError,ValueError,OverflowError) as exc:
        raise ValueError('wind heat duration must be finite nonnegative') from exc
    if not math.isfinite(dt) or dt<0:
        raise ValueError('wind heat duration must be finite nonnegative')
    if (not isinstance(heat_grids,Mapping) or not heat_grids or
        len(heat_grids)>4096 or
        any(not isinstance(h,HeatField3D) for h in heat_grids.values())):
        raise ValueError('wind heat requires bounded physical 3D heat owners')
    if len({id(v) for v in heat_grids.values()})!=len(heat_grids):
        raise ValueError('wind heat owners must not alias')
    if gas_grids is not None and (
        not isinstance(gas_grids,Mapping) or
        set(heat_grids)!=set(gas_grids)):
        raise ValueError('wind heat and gas owners must share region keys')

    first=next(iter(heat_grids.values()))
    shape=first.temperature.shape
    dx=first.dx
    c0=float((first.density*first.cp).flat[0])
    if not math.isfinite(c0) or c0<=0:
        raise ValueError('wind heat volumetric capacity must be positive finite')
    for key,h in heat_grids.items():
        if (h.temperature.shape!=shape or
            not math.isclose(h.dx,dx,rel_tol=1e-12) or
            not np.isfinite(h.temperature).all() or
            (h.temperature<=0).any()):
            raise ValueError('wind heat region geometry or temperature invalid')
        density_heat=h.density*h.cp
        if (not np.isfinite(density_heat).all() or
            (density_heat<=0).any() or
            not np.allclose(density_heat,c0,rtol=1e-12,atol=0.)):
            raise ValueError('wind heat mixing requires uniform volumetric heat capacity')
        if gas_grids is not None:
            owner=gas_grids[key]
            if (not isinstance(owner,GasSpeciesField3D) or
                owner.shape!=shape or
                not math.isclose(owner.dx,dx,rel_tol=1e-12)):
                raise ValueError('wind heat and gas geometry mismatch')
            if owner.flow is not None and not np.allclose(
                h.density,owner.flow.density,atol=0.,rtol=1e-12):
                raise ValueError('wind heat mass density differs from local MAC gas')
    network=validate_wind_network(faces,heat_grids,shape,dx)

    capacity=c0*dx**3
    temps={key:h.temperature.copy() for key,h in heat_grids.items()}
    delta={key:np.zeros(shape,dtype=float) for key in heat_grids}
    outgoing={key:np.zeros(shape,dtype=float) for key in heat_grids}
    directed={} if trace_faces else None
    transported=[]
    active_face_cells=0
    for face in sorted(faces,key=lambda x:(x.region_a,x.region_b)):
        a,b=face.region_a,face.region_b
        velocity=np.asarray(face.velocity_m_s,dtype=float)
        ia=((shape[0]-1,slice(None),slice(None))
            if b[0]!=a[0] else
            (slice(None),shape[1]-1,slice(None)))
        ib=((0,slice(None),slice(None))
            if b[0]!=a[0] else
            (slice(None),0,slice(None)))
        # The heat-exchange closure acts symmetrically across one shared
        # face. Unlike resolved fluid enthalpy, it cannot inject heat if
        # both neighboring physical temperatures are identical.
        fraction=abs(velocity)*(dt/dx)
        outgoing[a][ia]+=fraction
        outgoing[b][ib]+=fraction
        if (not np.isfinite(outgoing[a][ia]).all() or
            not np.isfinite(outgoing[b][ib]).all()):
            raise ValueError('wind heat CFL overflow')
        joules=fraction*capacity*(temps[a][ia]-temps[b][ib])
        if not np.isfinite(joules).all():
            raise ValueError('wind heat interface exchange overflow')
        delta[a][ia]-=joules
        delta[b][ib]+=joules
        transported.append(float(np.abs(joules).sum()))
        if trace_faces:
            a_to_b=float(np.maximum(joules,0.).sum())
            b_to_a=float(np.maximum(-joules,0.).sum())
            if a_to_b>0:
                directed.setdefault((a,b),[]).append(a_to_b)
            if b_to_a>0:
                directed.setdefault((b,a),[]).append(b_to_a)
        active_face_cells+=int(velocity.size)
    # Two-way symmetric mixing has a stricter monotonicity CFL than the
    # donor-only chemical species advection (0.45 vs 0.90).
    if any((frac>.45+1e-12).any() for frac in outgoing.values()):
        raise ValueError('wind heat exchange CFL exceeded')

    original=math.fsum(float((temps[k]*capacity).sum())
                       for k in sorted(temps))
    new={key:temps[key]+delta[key]/capacity for key in temps}
    final=math.fsum(float((new[k]*capacity).sum()) for k in sorted(new))
    if (not math.isfinite(original) or not math.isfinite(final) or
        not math.isclose(original,final,rel_tol=2e-12,abs_tol=1e-8) or
        any(not np.isfinite(t).all() or (t<=0).any()
            for t in new.values())):
        raise ArithmeticError('wind heat conservation / Kelvin positivity violated')

    report=dict(
        total_before_j=original,total_after_j=final,
        energy_transferred_j=math.fsum(transported),
        active_face_cells=active_face_cells,
        network=network,
        model='prescribed_wind_magnitude_finite_volume_symmetric_heat_mixing')
    if trace_faces:
        records=[dict(source_region=list(a),target_region=list(b),
                      quantity=math.fsum(directed[(a,b)]),unit='J')
                 for a,b in sorted(directed)]
        if not math.isclose(
            math.fsum(r['quantity'] for r in records),
            report['energy_transferred_j'],rel_tol=2e-12,abs_tol=1e-8):
            raise ArithmeticError('wind heat directional face total mismatch')
        for key in sorted(temps):
            incoming=math.fsum(r['quantity'] for r in records
                               if tuple(r['target_region'])==key)
            outbound=math.fsum(r['quantity'] for r in records
                               if tuple(r['source_region'])==key)
            before=float((temps[key]*capacity).sum())
            after=float((new[key]*capacity).sum())
            if not math.isclose(before+incoming-outbound,after,
                                rel_tol=2e-12,abs_tol=1e-8):
                raise ArithmeticError('wind heat regional face ownership mismatch')
        report['face_transfers']=records
    for key,h in heat_grids.items():
        h.temperature=new[key]
    return report
