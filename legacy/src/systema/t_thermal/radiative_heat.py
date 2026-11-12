"""Pairwise conservative diffuse-gray thermal radiation between real heat cells.

Users register explicit, non-overlapping facing surface *patch links*. The
solver exchanges sensible joules between authoritative HeatField3D cells,
not a shadow heat reservoir. It does NOT infer occlusion, surface normals,
dynamic view factors or photon transport from geometric solids.

For two equal-area diffuse-gray patches the effective resistance is
    R = 1/epsilon_a + 1/epsilon_b - 2 + 1/view_factor
and Q = sigma * area / R * (T_a^4 - T_b^4) * dt.

Boundary fluxes are accumulated from the same immutable input snapshot.
A strict finite-capacity explicit CFL bound protects the original physical
owners against negative temperatures. Everything commits only after global
energy and cell-wise provenance checks.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import math

import numpy as np

from systema.t_thermal.heat_field import HeatField3D

STEFAN_BOLTZMANN_W_M2_K4 = 5.670374419e-8
MAX_RADIATIVE_TEMPERATURE_K = 5000.


def _region(value):
    if (not isinstance(value,(tuple,list)) or len(value)!=2 or
        any(type(v) is not int or not 0<=v<64 for v in value)):
        raise ValueError('radiation region must be a (x,y) within 0..63')
    return tuple(value)


def _cell(value):
    if (not isinstance(value,(tuple,list)) or len(value)!=3 or
        any(type(v) is not int or v<0 for v in value)):
        raise ValueError('radiation cell requires three nonnegative integer indices')
    return tuple(value)


def _fraction(value,name):
    if isinstance(value,(bool,np.bool_)):
        raise ValueError(name+' must be finite and within (0,1]')
    try:
        x=float(value)
    except (TypeError,ValueError,OverflowError) as exc:
        raise ValueError(name+' must be finite and within (0,1]') from exc
    if not math.isfinite(x) or not 0<x<=1:
        raise ValueError(name+' must be finite and within (0,1]')
    return x


@dataclass(frozen=True)
class RadiativePatchLink:
    """An explicitly paired, equal-area two-surface radiation connection."""

    region_a: tuple[int,int]
    cell_a: tuple[int,int,int]
    region_b: tuple[int,int]
    cell_b: tuple[int,int,int]
    area_m2: float
    view_factor: float = 1.
    emissivity_a: float = 1.
    emissivity_b: float = 1.

    def __post_init__(self):
        for side in ('a','b'):
            object.__setattr__(
                self,'region_'+side,_region(getattr(self,'region_'+side)))
            object.__setattr__(
                self,'cell_'+side,_cell(getattr(self,'cell_'+side)))
        if (self.region_a,self.cell_a)==(self.region_b,self.cell_b):
            raise ValueError('radiation link cannot transfer heat to itself')
        if isinstance(self.area_m2,(bool,np.bool_)):
            raise ValueError('radiation area must be finite positive')
        try:
            area=float(self.area_m2)
        except (TypeError,ValueError,OverflowError) as exc:
            raise ValueError('radiation area must be finite positive') from exc
        if not math.isfinite(area) or area<=0:
            raise ValueError('radiation area must be finite positive')
        object.__setattr__(self,'area_m2',area)
        for name in ('view_factor','emissivity_a','emissivity_b'):
            object.__setattr__(self,name,_fraction(getattr(self,name),name))

    def to_dict(self):
        return dict(region_a=list(self.region_a),cell_a=list(self.cell_a),
                    region_b=list(self.region_b),cell_b=list(self.cell_b),
                    area_m2=self.area_m2,view_factor=self.view_factor,
                    emissivity_a=self.emissivity_a,emissivity_b=self.emissivity_b)

    @classmethod
    def from_dict(cls,document):
        if not isinstance(document,dict) or set(document)!={
                'region_a','cell_a','region_b','cell_b','area_m2',
                'view_factor','emissivity_a','emissivity_b'}:
            raise ValueError('invalid radiative patch link checkpoint')
        return cls(**document)


def exchange_radiative_patch_heat(
    grids: Mapping[tuple[int,int],HeatField3D],
    links: tuple[RadiativePatchLink,...] | list[RadiativePatchLink],
    *,duration_s: float,trace_faces: bool = False,
) -> dict:
    """Apply an explicit closed two-sided radiation exchange in joules.

    No surface is implicitly paired; links are external geometry assertions.
    Radiation and conduction remain different physical operators and may
    both act on the same owned field during a coupled World step.
    """
    if type(trace_faces) is not bool:
        raise ValueError('radiation trace_faces must be boolean')
    if isinstance(duration_s,(bool,np.bool_)):
        raise ValueError('radiation duration must be finite nonnegative')
    try:
        dt=float(duration_s)
    except (TypeError,ValueError,OverflowError) as exc:
        raise ValueError('radiation duration must be finite nonnegative') from exc
    if not math.isfinite(dt) or dt<0:
        raise ValueError('radiation duration must be finite nonnegative')
    if (not isinstance(grids,Mapping) or not grids or len(grids)>4096 or
        not isinstance(links,(tuple,list)) or not links or len(links)>8192):
        raise ValueError('radiation requires bounded registered heat owners and links')
    if any(not isinstance(item,RadiativePatchLink) for item in links):
        raise ValueError('radiation requires immutable RadiativePatchLink records')
    if len({id(v) for v in grids.values()})!=len(grids):
        raise ValueError('aliased radiative heat owners')

    originals={}
    capacities={}
    for key,field in sorted(grids.items()):
        _region(key)
        if not isinstance(field,HeatField3D):
            raise ValueError('radiation requires registered HeatField3D owners')
        if (not np.isfinite(field.temperature).all() or
            (field.temperature<=0).any()):
            raise ValueError('invalid radiative heat field temperature')
        cap=field.capacity
        if not np.isfinite(cap).all() or (cap<=0).any():
            raise ValueError('invalid radiative heat capacity')
        originals[key]=field.temperature.copy()
        capacities[key]=cap

    seen=set()
    delta={key:np.zeros_like(values) for key,values in originals.items()}
    incident={key:np.zeros_like(values) for key,values in originals.items()}
    face_rows=[]
    moved=[]
    for link in sorted(links,key=lambda item:(
            item.region_a,item.cell_a,item.region_b,item.cell_b)):
        a,b=link.region_a,link.region_b
        ca,cb=link.cell_a,link.cell_b
        pa=(a,ca);pb=(b,cb)
        identity=tuple(sorted((pa,pb)))
        if identity in seen:
            raise ValueError('duplicate radiation patch owner pair')
        seen.add(identity)
        if a not in originals or b not in originals:
            raise ValueError('radiation patch endpoint lacks a real heat field')
        if (any(i>=n for i,n in zip(ca,originals[a].shape)) or
            any(i>=n for i,n in zip(cb,originals[b].shape))):
            raise ValueError('radiation patch cell is outside registered grid')
        if link.area_m2>min(grids[a].dx**2,grids[b].dx**2)*(1+1e-12):
            raise ValueError('radiation patch area exceeds the actual cell face')
        ta=float(originals[a][ca]);tb=float(originals[b][cb])
        if max(ta,tb)>MAX_RADIATIVE_TEMPERATURE_K:
            raise ValueError('radiation temperature outside bounded validity range')
        resistance=(1./link.emissivity_a+1./link.emissivity_b-2.
                    +1./link.view_factor)
        conductance=(STEFAN_BOLTZMANN_W_M2_K4*link.area_m2/resistance
                     *(ta+tb)*(ta*ta+tb*tb))
        if not math.isfinite(conductance) or conductance<0:
            raise ValueError('radiation conductance overflow')
        q=conductance*(ta-tb)*dt
        if not math.isfinite(q):
            raise ValueError('radiation energy flux overflow')
        delta[a][ca]-=q
        delta[b][cb]+=q
        incident[a][ca]+=conductance*dt
        incident[b][cb]+=conductance*dt
        if not all(math.isfinite(x) for x in (
                delta[a][ca],delta[b][cb],incident[a][ca],incident[b][cb])):
            raise ValueError('radiation accumulated heat flux overflow')
        moved.append(abs(q))
        if trace_faces and q!=0.:
            first,second=(pa,pb) if q>0. else (pb,pa)
            face_rows.append(dict(
                source_region=list(first[0]),source_cell=list(first[1]),
                target_region=list(second[0]),target_cell=list(second[1]),
                quantity=abs(q),unit='J'))

    if any((incident[k]/capacities[k]>.9+1e-12).any()
           for k in originals):
        raise ValueError('radiation explicit CFL stability limit exceeded')
    before=math.fsum(float(np.sum(
        originals[k]*capacities[k])) for k in sorted(originals))
    staged={k:originals[k]+delta[k]/capacities[k] for k in originals}
    after=math.fsum(float(np.sum(
        staged[k]*capacities[k])) for k in sorted(originals))
    total=math.fsum(moved)
    if (not all(math.isfinite(x) for x in (before,after,total)) or
        any(not np.isfinite(t).all() or (t<=0).any()
            for t in staged.values()) or
        not math.isclose(before,after,rel_tol=2e-12,abs_tol=1e-8)):
        raise ArithmeticError('radiative energy conservation/positivity failed')
    if trace_faces:
        if not math.isclose(
                math.fsum(row['quantity'] for row in face_rows),total,
                rel_tol=2e-12,abs_tol=1e-8):
            raise ArithmeticError('radiation patch journal disagrees with solver')
        for key in sorted(originals):
            for cell in np.ndindex(originals[key].shape):
                received=math.fsum(row['quantity'] for row in face_rows
                    if tuple(row['target_region'])==key and
                       tuple(row['target_cell'])==cell)
                sent=math.fsum(row['quantity'] for row in face_rows
                    if tuple(row['source_region'])==key and
                       tuple(row['source_cell'])==cell)
                if not math.isclose(
                        float(delta[key][cell]),received-sent,
                        rel_tol=2e-12,abs_tol=1e-8):
                    raise ArithmeticError('radiation per-cell heat ledger failed')
    # Commit once, only after every field/cell has passed validation.
    for key,field in grids.items():
        field.temperature=staged[key]
    result=dict(energy_transferred_j=total,link_count=len(seen),
                energy_before_j=before,energy_after_j=after,
                model='paired_diffuse_gray_stefan_boltzmann_surfaces')
    if trace_faces:
        result['face_transfers']=face_rows
    return result
