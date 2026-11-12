"""Conservative prescribed wind exchange between registered 3D gas regions.

RegionalWindFace stores *externally imposed* signed normal velocity [m/s]
on the +X or +Y face linking two adjacent 3D gas owners. Positive velocity
means region_a -> region_b. The 2D face is (tangential-cell, z-cell), so
opposing streams at different heights/tangential lanes are representable.

The network must be volume balanced per region and vertical stratum.
This conserves each gaseous chemical species in the full World and precludes
an unmodeled accumulating *coarse* air mass. It does not model local
cell-wise incompressible pressure/velocity, air enthalpy, or feedback to MAC:
these are prescribed wind forcing, not inter-region Navier-Stokes CFD.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import math

import numpy as np

from systema.f_fluids.gas_transport import GasSpeciesField3D


@dataclass(frozen=True)
class RegionalWindFace:
    """Persistent immutable, directed-pair normal wind boundary in SI units."""

    region_a: tuple[int, int]
    region_b: tuple[int, int]
    velocity_m_s: tuple[tuple[float, ...], ...]

    def __post_init__(self):
        for name in ('region_a','region_b'):
            value=getattr(self,name)
            if (not isinstance(value,(tuple,list)) or len(value)!=2 or
                any(type(x) is not int or x<0 or x>=64 for x in value)):
                raise ValueError('wind face region must be a valid (x,y)')
            object.__setattr__(self,name,tuple(value))
        a,b=self.region_a,self.region_b
        if not (b==(a[0]+1,a[1]) or b==(a[0],a[1]+1)):
            raise ValueError('wind face requires adjacent +X or +Y regions')
        try:
            raw=np.asarray(self.velocity_m_s,dtype=np.float64)
        except (TypeError,ValueError,OverflowError) as exc:
            raise ValueError('wind velocity must be finite rectangular 2D field') from exc
        if (raw.ndim!=2 or min(raw.shape)<2 or raw.size>1_000_000 or
            not np.isfinite(raw).all()):
            raise ValueError('wind velocity must be finite rectangular 2D field')
        object.__setattr__(
            self,'velocity_m_s',
            tuple(tuple(float(value) for value in line) for line in raw))

    def to_dict(self):
        return dict(region_a=list(self.region_a),
                    region_b=list(self.region_b),
                    velocity_m_s=[list(line) for line in self.velocity_m_s])

    @classmethod
    def from_dict(cls,data):
        if not isinstance(data,dict) or set(data)!={
            'region_a','region_b','velocity_m_s'}:
            raise ValueError('invalid prescribed wind face checkpoint')
        return cls(**data)


def validate_wind_network(
    faces, region_keys, shape: tuple[int,int,int], dx: float,
):
    """Fail closed on duplicates, geometry mismatch and unbalanced air volume.

    The stationary-air approximation is valid only for no coarse net volume
    inflow to any region at each Z layer. Smaller-scale divergence inside
    each volume is not represented and remains a model limitation.
    """
    if (not isinstance(faces,(tuple,list)) or not faces or
        len(faces)>4096):
        raise ValueError('nonempty bounded wind face network required')
    if len(shape)!=3 or min(shape)<2 or not math.isfinite(dx) or dx<=0:
        raise ValueError('wind network requires valid 3D grid geometry')
    owners=set(region_keys)
    seen=set()
    balance={k:np.zeros(shape[2]) for k in owners}
    scale={k:np.zeros(shape[2]) for k in owners}
    for f in faces:
        if not isinstance(f,RegionalWindFace):
            raise ValueError('registered wind face objects required')
        a,b=f.region_a,f.region_b
        if a not in owners or b not in owners:
            raise ValueError('wind face endpoint lacks an active physical gas owner')
        if (a,b) in seen:
            raise ValueError('duplicate wind face ownership')
        seen.add((a,b))
        desired=((shape[1],shape[2]) if b[0]!=a[0]
                 else (shape[0],shape[2]))
        vel=np.asarray(f.velocity_m_s,dtype=np.float64)
        if vel.shape!=desired:
            raise ValueError('wind face 3D boundary cross section mismatch')
        # Face area in m^2, wind velocity in m/s -> m^3/s.
        q=vel*dx**2
        per_z=np.sum(q,axis=0)
        absolute=np.sum(np.abs(q),axis=0)
        balance[a]-=per_z
        balance[b]+=per_z
        scale[a]+=absolute
        scale[b]+=absolute
    for key in sorted(owners):
        if any(abs(balance[key][z])>
               max(1e-12,1e-11*scale[key][z])
               for z in range(shape[2])):
            raise ValueError('wind air volume is not balanced per region and Z layer')
    return dict(face_count=len(seen),dx_m=dx,
                max_volume_imbalance_m3_s=max(
                    (float(np.max(np.abs(balance[k])))
                     for k in sorted(owners)),default=0.))


def exchange_wind_gas_region_boundaries(
    grids: Mapping[tuple[int,int],GasSpeciesField3D],
    faces: tuple[RegionalWindFace,...] | list[RegionalWindFace],
    *,duration_s: float,trace_faces: bool=False,
) -> dict:
    """Apply explicit upwind *molecular* transfers from true donor gas cells.

    Quantities are [mol], no chemical source/pressure/enthalpy is invented.
    A strictly bounded sum of outgoing swept volume per donor cell ensures
    positivity. The original owner arrays are committed only if all species,
    regional balances, inventories and directed face audit pass.
    """
    if type(trace_faces) is not bool:
        raise ValueError('wind trace_faces must be boolean')
    if isinstance(duration_s,(bool,np.bool_)):
        raise ValueError('wind duration must be finite nonnegative')
    try:
        dt=float(duration_s)
    except (TypeError,ValueError,OverflowError) as exc:
        raise ValueError('wind duration must be finite nonnegative') from exc
    if not math.isfinite(dt) or dt<0:
        raise ValueError('wind duration must be finite nonnegative')
    if (not isinstance(grids,Mapping) or not grids or len(grids)>4096 or
        any(not isinstance(f,GasSpeciesField3D) for f in grids.values())):
        raise ValueError('wind requires registered bounded 3D gas owners')
    if len({id(v) for v in grids.values()})!=len(grids):
        raise ValueError('wind cannot alias two region gas owners')
    first=next(iter(grids.values()))
    shape=first.shape
    dx=first.dx
    species=sorted({name for field in grids.values()
                    for name in field.concentrations})
    for field in grids.values():
        if field.shape!=shape or not math.isclose(field.dx,dx,rel_tol=1e-12):
            raise ValueError('wind gas shape/pitch mismatch')
        if any((field.concentrations[name].shape!=shape or
                not np.isfinite(field.concentrations[name]).all() or
                (field.concentrations[name]<0).any())
               for name in field.concentrations):
            raise ValueError('nonfinite or negative prescribed-wind gas inventory')
    constraints=validate_wind_network(faces,grids,shape,dx)
    initial={name:math.fsum(grids[k].total_moles(name) for k in sorted(grids))
             for name in species}
    if not all(math.isfinite(value) for value in initial.values()):
        raise ValueError('wind gas inventory overflow')
    staged={k:{name:grids[k].concentrations.get(
                 name,np.zeros(shape,dtype=float)).copy()
               for name in species}
            for k in sorted(grids)}
    swept={k:np.zeros(shape,dtype=np.float64) for k in grids}
    moved={name:[] for name in species}
    directed={} if trace_faces else None
    face_cells=0
    for face in sorted(faces,key=lambda f:(f.region_a,f.region_b)):
        a,b=face.region_a,face.region_b
        vel=np.asarray(face.velocity_m_s,dtype=np.float64)
        if b[0]!=a[0]:
            ia=(shape[0]-1,slice(None),slice(None))
            ib=(0,slice(None),slice(None))
        else:
            ia=(slice(None),shape[1]-1,slice(None))
            ib=(slice(None),0,slice(None))
        # The swept volume divided by one donor cell's physical volume.
        positive=dt*np.maximum(vel,0.)/dx
        negative=dt*np.maximum(-vel,0.)/dx
        swept[a][ia]+=positive
        swept[b][ib]+=negative
        if (not np.isfinite(swept[a][ia]).all() or
            not np.isfinite(swept[b][ib]).all()):
            raise ValueError('wind boundary CFL overflow')
        for name in species:
            ca=grids[a].concentrations.get(name)
            cb=grids[b].concentrations.get(name)
            source_a=0. if ca is None else ca[ia]
            source_b=0. if cb is None else cb[ib]
            signed=positive*source_a-negative*source_b
            if not np.isfinite(signed).all():
                raise ValueError('wind gas face mole flux overflow')
            staged[a][name][ia]-=signed
            staged[b][name][ib]+=signed
            forward=float((positive*source_a).sum()*dx**3)
            backward=float((negative*source_b).sum()*dx**3)
            moved[name].extend((forward,backward))
            if trace_faces:
                if forward>0:
                    directed.setdefault((a,b,name),[]).append(forward)
                if backward>0:
                    directed.setdefault((b,a,name),[]).append(backward)
        face_cells+=int(vel.size)
    if any((fraction>.9+1e-12).any() for fraction in swept.values()):
        raise ValueError('wind boundary donor CFL exceeded')
    final={name:math.fsum(
             float(staged[k][name].sum()*dx**3) for k in sorted(grids))
           for name in species}
    if (any(not math.isfinite(final[name]) or
            not math.isclose(initial[name],final[name],rel_tol=2e-12,
                             abs_tol=1e-11) for name in species) or
        any(not np.isfinite(array).all() or (array< -1e-12).any()
            for bundle in staged.values() for array in bundle.values())):
        raise ArithmeticError('wind molecular conservation/positivity failed')
    report=dict(
        moles_before=initial,moles_after=final,
        transported_moles={name:math.fsum(moved[name]) for name in species},
        active_face_cells=face_cells,
        velocity_network=constraints,
        transport_model='externally_prescribed_volume_balanced_upwind_wind')
    if trace_faces:
        records=[dict(source_region=list(a),target_region=list(b),
                      species=name,quantity=math.fsum(directed[(a,b,name)]),
                      unit='mol')
                 for a,b,name in sorted(directed)]
        for name in species:
            from_faces=math.fsum(r['quantity'] for r in records
                                 if r['species']==name)
            if not math.isclose(from_faces,report['transported_moles'][name],
                                rel_tol=2e-12,abs_tol=1e-11):
                raise ArithmeticError('wind directed face ledger mismatch')
        # A directional event must agree with EACH REGION's real stock change,
        # not merely the net global molecule inventory.
        for name in species:
            for key in sorted(grids):
                incoming=math.fsum(r['quantity'] for r in records
                                   if r['species']==name and
                                   tuple(r['target_region'])==key)
                outgoing=math.fsum(r['quantity'] for r in records
                                   if r['species']==name and
                                   tuple(r['source_region'])==key)
                before=grids[key].total_moles(name)
                after=float(staged[key][name].sum()*dx**3)
                if not math.isclose(before+incoming-outgoing,after,
                                    rel_tol=2e-12,abs_tol=1e-11):
                    raise ArithmeticError('wind face ownership stock audit failed')
        report['face_transfers']=records
    # No physical mutation before this single successful validation barrier.
    for key,field in grids.items():
        for name in species:
            if name in field.concentrations or np.any(staged[key][name]>0):
                field.concentrations[name]=staged[key][name]
    return report
