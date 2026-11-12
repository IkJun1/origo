"""3D-DDA occupied-voxel ray traversal for bounded-resolution RGB/audio.

Traverses only the integer lattice cells intersected by a ray, instead of
testing every exposed cell against every pixel. Memory is O(number of rays),
per-ray traversal <= Nx+Ny+Nz; no fabricated bounding-sphere hits.
The same occupied cell/material grid used by mechanics defines all hits.
"""
from __future__ import annotations
import math
import numpy as np
from systema.k_mechanics.voxel_contacts import rotation_matrix
from systema.m_matter.materials import get_material


def cast_grid_dda(camera_origin,world_rays,body,solid,max_steps=150000):
    rays=np.asarray(world_rays,dtype=float)
    origin=np.asarray(camera_origin,dtype=float)
    if (rays.ndim!=2 or rays.shape[1]!=3 or origin.shape!=(3,)
        or not np.isfinite(rays).all() or not np.isfinite(origin).all()
        or isinstance(max_steps,bool) or not isinstance(max_steps,int)
        or max_steps<1):
        raise ValueError('invalid finite 3D DDA ray request')
    n=len(rays)
    depth=np.full(n,np.inf)
    normals=np.zeros((n,3),dtype=float)
    colors=np.zeros((n,3),dtype=np.uint8)
    if n==0 or not solid.occupied:
        return depth,normals,colors
    shape=np.asarray(solid.cells.shape,dtype=int)
    # Hard step bound applies per ray; fail loudly if the domain is too
    # extended to prove the first hit within the computational budget.
    if int(shape.sum())+3>max_steps:
        raise RuntimeError('3D DDA ray traversal exceeds bounded step budget')
    R=rotation_matrix(body.orientation)
    local_o=(origin-np.asarray(body.position,dtype=float))@R
    local_dirs=rays@R
    bounds_lo=solid.origin
    bounds_hi=solid.origin+shape*solid.pitch
    eps=max(1e-10,1e-10*solid.pitch)
    for ray_index,dir in enumerate(local_dirs):
        near=-math.inf
        far=math.inf
        entry_axis=-1
        valid=True
        for axis in range(3):
            velocity=float(dir[axis])
            if abs(velocity)<1e-14:
                if local_o[axis]<bounds_lo[axis] or local_o[axis]>bounds_hi[axis]:
                    valid=False
                    break
                continue
            t1=(bounds_lo[axis]-local_o[axis])/velocity
            t2=(bounds_hi[axis]-local_o[axis])/velocity
            start=min(t1,t2)
            end=max(t1,t2)
            if start>near:
                near=start
                entry_axis=axis
            far=min(far,end)
        if not valid or far<=max(near,0.)+eps:
            continue
        current_t=max(near,0.)
        probe=local_o+(current_t+eps)*dir
        cell=np.clip(np.floor((probe-bounds_lo)/solid.pitch).astype(int),0,shape-1)
        steps=np.sign(dir).astype(int)
        for _ in range(int(shape.sum())+3):
            if np.any(cell<0) or np.any(cell>=shape):
                break
            next_times=np.full(3,math.inf)
            for axis in range(3):
                if steps[axis]==0:
                    continue
                edge=(bounds_lo[axis]+(cell[axis]+(1 if steps[axis]>0 else 0))
                      *solid.pitch)
                next_times[axis]=(edge-local_o[axis])/dir[axis]
            crossing_axis=int(np.argmin(next_times))
            next_t=float(next_times[crossing_axis])
            if solid.cells[tuple(cell)]:
                inside=current_t<=eps
                t_hit=next_t if inside else current_t
                if math.isfinite(t_hit) and eps<t_hit<=far+eps:
                    axis=crossing_axis if inside else entry_axis
                    if axis<0:axis=crossing_axis
                    local_norm=np.zeros(3)
                    local_norm[axis]=steps[axis]*(1 if inside else -1)
                    normals[ray_index]=local_norm@R.T
                    material=(solid.material if solid.material_labels is None else
                              solid.material_palette[int(solid.material_labels[tuple(cell)])])
                    colors[ray_index]=get_material(material).rgb
                    depth[ray_index]=t_hit
                break
            if not math.isfinite(next_t) or next_t>far+eps:
                break
            current_t=next_t
            # Corner/edge crossings leave all cells simultaneously. Do not
            # treat infinitesimal corner grazing as a collision with an
            # adjacent non-intersected occupied cube.
            crossing=np.flatnonzero(np.abs(next_times-next_t)<=eps)
            cell[crossing]+=steps[crossing]
            entry_axis=crossing_axis
    return depth,normals,colors
