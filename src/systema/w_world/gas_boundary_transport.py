"""Closed 3D gas-species diffusion across authoritative active region fields.

Only Fickian molecular diffusion between the *actual* GasSpeciesField3D
concentration inventories is calculated. The regional ledger is NOT credited
with a duplicate copy. Reactive chemistry, gas enthalpy, pressure/density
feedback, bulk air advection and dormant-boundary exchange are separate.

Transfer units: concentration [mol/m3], diffusion [m2/s], dx [m],
face molar quantity [mol] = (D_harmonic*dt/dx²) * (c_a-c_b)*dx³.
"""
from __future__ import annotations

import math
from collections.abc import Mapping

import numpy as np

from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.c_chemistry.reactive_objects import GASEOUS


def exchange_gas_region_boundaries(
    grids: Mapping[tuple[int, int], GasSpeciesField3D],
    *, duration_s: float, trace_faces: bool = False,
) -> dict[str, object]:
    """Conservative simultaneous face diffusion, fail-closed and deterministic.

    Explicit boundary Courant: sum(D_face*dt/dx²) <= .9 for each interface
    cell. The full recipient/donor distribution is computed from unchanged
    initial species concentrations, then committed only when all species
    remain finite/nonnegative and every tracked species mole count closes.
    """
    if type(trace_faces) is not bool:
        raise ValueError('trace_faces must be boolean')
    if not isinstance(grids, Mapping) or not grids or len(grids)>4096:
        raise ValueError('nonempty bounded active gas field mapping required')
    if isinstance(duration_s,(bool,np.bool_)):
        raise ValueError('invalid gas boundary time')
    try:
        dt=float(duration_s)
    except (TypeError,ValueError,OverflowError) as exc:
        raise ValueError('invalid gas boundary time') from exc
    if not math.isfinite(dt) or dt<0:
        raise ValueError('gas boundary duration must be finite and nonnegative')

    fields:dict[tuple[int,int],GasSpeciesField3D]={}
    seen=set()
    shape=None
    dx=None
    species=set()
    for key,field in grids.items():
        if (not isinstance(key,tuple) or len(key)!=2 or
            any(isinstance(x,(bool,np.bool_)) or
                not isinstance(x,(int,np.integer)) or not 0<=x<64 for x in key)):
            raise ValueError('gas region key must be integer (x,y) in [0,63]')
        location=(int(key[0]),int(key[1]))
        if not isinstance(field,GasSpeciesField3D):
            raise ValueError('actual GasSpeciesField3D owner required')
        if location in fields or id(field) in seen:
            raise ValueError('duplicate gas field region or owner')
        seen.add(id(field))
        if shape is None:
            shape=field.shape
            dx=float(field.dx)
        if (field.shape!=shape or
            not math.isclose(field.dx,dx,rel_tol=1e-12,abs_tol=0.)):
            raise ValueError('gas region shape and pitch mismatch')
        if (not math.isfinite(field.diffusion_m2_s) or
            field.diffusion_m2_s<0 or
            any(name not in GASEOUS or
                c.shape!=shape or
                not np.isfinite(c).all() or (c<0).any()
                for name,c in field.concentrations.items())):
            raise ValueError('invalid gas region diffusivity or concentrations')
        fields[location]=field
        species.update(field.concentrations)

    assert shape is not None and dx is not None
    ordered_species=sorted(species)
    initial={
        name:math.fsum(float(fields[k].concentrations[name].sum()*dx**3)
                       for k in sorted(fields) if name in fields[k].concentrations)
        for name in ordered_species
    }
    if not all(math.isfinite(v) for v in initial.values()):
        raise ValueError('gas region total inventory overflow')
    staged={
        k:{name:fields[k].concentrations.get(
               name,np.zeros(shape,dtype=float)).copy()
           for name in ordered_species}
        for k in fields
    }
    degree={k:np.zeros(shape,dtype=float) for k in fields}
    transfer={name:0. for name in ordered_species}
    directional={} if trace_faces else None
    faces=0

    # Only +X, +Y interfaces; each physical face is calculated exactly once.
    for a in sorted(fields):
        for b,axis in (((a[0]+1,a[1]),0),((a[0],a[1]+1),1)):
            if b not in fields:
                continue
            if axis==0:
                ai=(shape[0]-1,slice(None),slice(None))
                bi=(0,slice(None),slice(None))
            else:
                ai=(slice(None),shape[1]-1,slice(None))
                bi=(slice(None),0,slice(None))
            da=fields[a].diffusion_m2_s
            db=fields[b].diffusion_m2_s
            if da==0 or db==0:
                factor=0.
            else:
                low=min(da,db)
                factor=(2.*low/(1.+low/max(da,db)))*(dt/dx**2)
            if not math.isfinite(factor):
                raise ValueError('gas region Courant overflow')
            degree[a][ai]+=factor
            degree[b][bi]+=factor
            if (not np.isfinite(degree[a][ai]).all() or
                not np.isfinite(degree[b][bi]).all()):
                raise ValueError('gas region Courant overflow')
            for name in ordered_species:
                # Both arrays reference pre-step concentrations for this face.
                va=fields[a].concentrations.get(name)
                vb=fields[b].concentrations.get(name)
                ca=0. if va is None else va[ai]
                cb=0. if vb is None else vb[bi]
                dc=factor*(ca-cb)
                if not np.isfinite(dc).all():
                    raise ValueError('gas region concentration flux overflow')
                staged[a][name][ai]-=dc
                staged[b][name][bi]+=dc
                transfer[name]+=float(np.abs(dc).sum()*dx**3)
                if trace_faces:
                    forward=float(np.maximum(dc,0.).sum()*dx**3)
                    backward=float(np.maximum(-dc,0.).sum()*dx**3)
                    if forward>0:
                        directional.setdefault((a,b,name),[]).append(forward)
                    if backward>0:
                        directional.setdefault((b,a,name),[]).append(backward)
            faces+=int(np.prod(staged[a][ordered_species[0]][ai].shape)) if ordered_species else 0

    if any((deg>.9+1e-12).any() for deg in degree.values()):
        raise ValueError('gas region explicit CFL exceeded')
    final={}
    for name in ordered_species:
        final[name]=math.fsum(float(staged[k][name].sum()*dx**3)
                              for k in sorted(fields))
        if (not math.isfinite(final[name]) or
            not math.isclose(initial[name],final[name],rel_tol=2e-12,abs_tol=1e-11)):
            raise ArithmeticError(f'gas region {name} molecular inventory not conserved')
    if any(not np.isfinite(v).all() or (v < -1e-12).any()
           for bundle in staged.values() for v in bundle.values()):
        raise ArithmeticError('negative/nonfinite gas concentration after boundary exchange')
    for key,field in fields.items():
        for name in ordered_species:
            # Do not turn an absent zero species into a registered state on
            # a no-flux/zero-duration call.
            if name in field.concentrations or np.any(staged[key][name] > 0.):
                field.concentrations[name]=staged[key][name]
    report=dict(moles_before=initial,moles_after=final,
                transported_moles=transfer,active_faces=faces)
    if trace_faces:
        report['face_transfers']=[
            dict(source_region=list(src),target_region=list(dst),
                 species=name,quantity=math.fsum(directional[(src,dst,name)]),
                 unit='mol')
            for src,dst,name in sorted(directional)]
    return report
