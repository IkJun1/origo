"""Wind-strength-weighted exchange of real 3D sensible heat across regions.

This deliberately implements a CONSERVATIVE THERMAL MIXING CLOSURE, not
bulk-air enthalpy advection. The inherited RegionalWindFace contains external
wind speed but no resolved air mass/density or face pressure. It would be
wrong to apply a one-way enthalpy flux to fixed-volume thermal cells without
the compensating cell-wise air mass transport.

For each shared face, the two registered heat cells exchange
    q[J] = (rho*cp)[J/(m3 K)] * |wind|[m/s] * dt[s] * dx2[m2]
           * ((T_a-T_ref) - (T_b-T_ref))[K].
Thus there is no artificial heat flow when T_a==T_b at ANY temperature.
Both equal-and-opposite updates act on the same authoritative HeatField3D
cell energy. Signed winds determine the mixing strength and gas transfer
elsewhere, not the direction of net sensible energy (hot -> cold).
"""
from __future__ import annotations

from collections.abc import Mapping
import math
import numpy as np

from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.w_world.inter_region_wind import RegionalWindFace, validate_wind_network


def exchange_wind_heat_region_boundaries(
    heat_grids: Mapping[tuple[int,int],HeatField3D],
    gas_grids: Mapping[tuple[int,int],GasSpeciesField3D],
    faces: tuple[RegionalWindFace,...] | list[RegionalWindFace],
    *,duration_s: float,reference_k: float = 300.,
    trace_faces: bool = False,
) -> dict:
    """Conserve real sensible heat through bounded wind-strength face mixing.

    Explicit scheme sums |wind|*dt/dx over ALL touching faces per cell;
    <=.9 guarantees each new temperature remains a convex combination of
    existing positive temperatures. Enforces a globally uniform rho*cp
    carrier capacity; fixed rock or variable-density heat must not be
    treated as homogeneous air.
    """
    if type(trace_faces) is not bool:
        raise ValueError('wind heat trace_faces must be boolean')
    if isinstance(duration_s,(bool,np.bool_)):
        raise ValueError('wind heat duration must be finite and nonnegative')
    try:
        dt=float(duration_s)
    except (ValueError,TypeError,OverflowError) as exc:
        raise ValueError('wind heat duration must be finite and nonnegative') from exc
    if not math.isfinite(dt) or dt<0:
        raise ValueError('wind heat duration must be finite and nonnegative')
    if isinstance(reference_k,(bool,np.bool_)):
        raise ValueError('wind heat reference Kelvin must be finite and positive')
    try:
        ref=float(reference_k)
    except (TypeError,ValueError,OverflowError) as exc:
        raise ValueError('wind heat reference Kelvin must be finite and positive') from exc
    if not math.isfinite(ref) or ref<=0:
        raise ValueError('wind heat reference Kelvin must be finite and positive')
    if (not isinstance(heat_grids,Mapping) or not heat_grids or
        len(heat_grids)>4096 or
        not isinstance(gas_grids,Mapping) or
        set(heat_grids)!=set(gas_grids)):
        raise ValueError('wind heat requires matching registered heat and gas owners')
    if (len({id(f) for f in heat_grids.values()})!=len(heat_grids) or
        len({id(f) for f in gas_grids.values()})!=len(gas_grids)):
        raise ValueError('wind heat cannot alias two physical region owners')

    shape=None
    dx=None
    capacity_density=None
    temps={}
    capacities={}
    for key,heat in sorted(heat_grids.items()):
        gas=gas_grids[key]
        if not isinstance(heat,HeatField3D) or not isinstance(gas,GasSpeciesField3D):
            raise ValueError('wind heat requires actual heat and gas field owners')
        if shape is None:
            shape=heat.temperature.shape
            dx=float(heat.dx)
        if (heat.temperature.shape!=shape or gas.shape!=shape or
            not math.isclose(float(heat.dx),dx,rel_tol=1e-12,abs_tol=0.) or
            not math.isclose(float(gas.dx),dx,rel_tol=1e-12,abs_tol=0.)):
            raise ValueError('wind heat 3D field shape and pitch mismatch')
        if (any(not np.isfinite(arr).all() for arr in (
                    heat.temperature,heat.density,heat.cp)) or
            (heat.temperature<=0).any() or
            (heat.density<=0).any() or
            (heat.cp<=0).any()):
            raise ValueError('wind heat requires finite positive thermal material')
        local=heat.density*heat.cp
        if not np.isfinite(local).all() or (local<=0).any():
            raise ValueError('wind heat volumetric capacity overflow')
        if capacity_density is None:
            capacity_density=float(local.flat[0])
        if not np.allclose(local,capacity_density,rtol=1e-12,atol=0.):
            raise ValueError('wind heat requires homogeneous gas volumetric heat capacity')
        if gas.flow is not None and not np.allclose(
                heat.density,gas.flow.density,rtol=1e-12,atol=0.):
            raise ValueError('wind heat MAC owner density does not match heat material')
        # Treat the constant-density carrier as a small-temperature closure.
        # This does not claim accurate high-temperature combustion enthalpy.
        if np.any(np.abs(heat.temperature-ref)>0.1*ref+1e-12):
            raise ValueError('wind heat outside small-temperature carrier validity range')
        temps[key]=heat.temperature.copy()
        capacities[key]=heat.capacity.copy()

    assert dx is not None and shape is not None and capacity_density is not None
    network=validate_wind_network(faces,gas_grids,shape,dx)
    delta={k:np.zeros(shape,dtype=np.float64) for k in temps}
    incident={k:np.zeros(shape,dtype=np.float64) for k in temps}
    directional={} if trace_faces else None
    transfers=[]
    face_cells=0
    for f in sorted(faces,key=lambda face:(face.region_a,face.region_b)):
        a,b=f.region_a,f.region_b
        if b[0]!=a[0]:
            ia=(shape[0]-1,slice(None),slice(None))
            ib=(0,slice(None),slice(None))
        else:
            ia=(slice(None),shape[1]-1,slice(None))
            ib=(slice(None),0,slice(None))
        v=np.asarray(f.velocity_m_s,dtype=float)
        swept=dt*np.abs(v)/dx
        if not np.isfinite(swept).all():
            raise ValueError('wind heat boundary CFL overflow')
        incident[a][ia]+=swept
        incident[b][ib]+=swept
        # The reference cancels exactly; relative *contrast* is the
        # energy-bearing anomaly, not a one-way enthalpy mass flux.
        q=capacity_density * (dx**3) * swept * (temps[a][ia]-temps[b][ib])
        if not np.isfinite(q).all():
            raise ValueError('wind heat face exchange overflow')
        delta[a][ia]-=q
        delta[b][ib]+=q
        transfers.append(float(np.abs(q).sum()))
        if trace_faces:
            forward=float(np.maximum(q,0.).sum())
            backward=float(np.maximum(-q,0.).sum())
            if forward>0:
                directional.setdefault((a,b),[]).append(forward)
            if backward>0:
                directional.setdefault((b,a),[]).append(backward)
        face_cells+=int(q.size)
    if any((array>.9+1e-12).any() or not np.isfinite(array).all()
           for array in incident.values()):
        raise ValueError('wind heat boundary CFL exceeded')

    before=math.fsum(float((temps[k]*capacities[k]).sum()) for k in sorted(temps))
    staged={k:temps[k]+delta[k]/capacities[k] for k in sorted(temps)}
    after=math.fsum(float((staged[k]*capacities[k]).sum()) for k in sorted(temps))
    moved=math.fsum(transfers)
    if (not math.isfinite(before) or not math.isfinite(after) or
        not math.isfinite(moved) or
        not math.isclose(before,after,rel_tol=2e-12,abs_tol=1e-8) or
        any(not np.isfinite(arr).all() or (arr<=0).any()
            for arr in staged.values())):
        raise ArithmeticError('wind heat sensible energy conservation/positivity failed')
    report=dict(
        energy_transferred_j=moved,total_before_j=before,total_after_j=after,
        active_face_cells=face_cells,temperature_reference_k=ref,
        transport_model='wind_strength_weighted_conservative_temperature_contrast_exchange',
        velocity_network=network)
    if trace_faces:
        records=[dict(source_region=list(a),target_region=list(b),
                      quantity=math.fsum(directional[(a,b)]),unit='J')
                 for a,b in sorted(directional)]
        if not math.isclose(
                math.fsum(item['quantity'] for item in records),moved,
                rel_tol=2e-12,abs_tol=1e-8):
            raise ArithmeticError('wind heat face journal disagrees with solver')
        for key in sorted(temps):
            received=math.fsum(row['quantity'] for row in records
                               if tuple(row['target_region'])==key)
            sent=math.fsum(row['quantity'] for row in records
                           if tuple(row['source_region'])==key)
            original=float((temps[key]*capacities[key]).sum())
            candidate=float((staged[key]*capacities[key]).sum())
            if not math.isclose(original+received-sent,candidate,
                                rel_tol=2e-12,abs_tol=1e-8):
                raise ArithmeticError('wind heat region stock-change audit failed')
        report['face_transfers']=records
    # All physical owners remain untouched until each audit succeeds.
    for key,heat in heat_grids.items():
        heat.temperature=staged[key]
    return report
