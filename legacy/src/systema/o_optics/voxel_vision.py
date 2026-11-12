"""Reference camera intersections with authoritative, oriented occupied voxels.

The broadphase and numerical model in Mechanics may use the shape's bounding
radius, but the RGB camera must not draw that radius as an imaginary solid.
Only exposed occupied cubes are intersected, with material labels read from
the same VoxelSolid that supports physics, wear and fracture.

This is a deliberately bounded CPU reference ray caster, not a GPU rasterizer
or an arbitrary triangle-mesh renderer. Complexity is O(rays * surface voxels).
"""
from __future__ import annotations

import numpy as np
from systema.m_matter.materials import get_material
from systema.k_mechanics.voxel_contacts import boundary_centers, rotation_matrix
from systema.o_optics.voxel_raymarch import cast_grid_dda


def cast_voxel_rays(camera_origin, world_rays, body, solid, *,
                    max_surface_voxels=4096):
    """Return (distance, outward normal, RGB) per ray; distance=inf on miss.

    Local rays are transformed with the body's actual orientation and the
    surface cubes with the solid's actual local material/occupancy geometry.
    Entry and exit slabs handle cameras starting inside a voxel safely.
    """
    solid.require_current(body)
    rays=np.asarray(world_rays,dtype=float)
    origin=np.asarray(camera_origin,dtype=float)
    if rays.ndim!=2 or rays.shape[1]!=3 or origin.shape!=(3,):
        raise ValueError('voxel ray casting requires Nx3 rays and a 3D origin')
    if not np.isfinite(rays).all() or not np.isfinite(origin).all():
        raise ValueError('voxel rays and camera origin must be finite')
    if isinstance(max_surface_voxels,bool) or max_surface_voxels<1:
        raise ValueError('invalid voxel camera surface budget')
    if solid.occupied>max_surface_voxels:
        return cast_grid_dda(camera_origin,world_rays,body,solid)
    centers=boundary_centers(solid)
    if len(centers)>max_surface_voxels:
        return cast_grid_dda(camera_origin,world_rays,body,solid)
    n=len(rays)
    depth=np.full(n,np.inf,dtype=float)
    rgb=np.zeros((n,3),dtype=np.uint8)
    normal=np.zeros((n,3),dtype=float)
    if not len(centers) or not n:
        return depth,normal,rgb
    # Row vectors: local ray = world ray @ R; local origin = R.T @ offset.
    rot=rotation_matrix(body.orientation)
    local_origin=(origin-np.asarray(body.position,dtype=float))@rot
    local_rays=rays@rot
    pitch=float(solid.pitch)
    indices=solid._boundary_indices_cache[1]
    for idx,center in zip(indices,centers):
        lo=center-pitch*.5
        hi=center+pitch*.5
        entry_components=np.empty((n,3),dtype=float)
        exit_components=np.empty((n,3),dtype=float)
        outside_parallel=np.zeros(n,dtype=bool)
        for axis in range(3):
            velocity=local_rays[:,axis]
            parallel=np.abs(velocity)<1e-12
            outside_parallel |= parallel & (
                (local_origin[axis]<lo[axis]) |
                (local_origin[axis]>hi[axis]))
            safe_velocity=np.where(parallel,1.,velocity)
            first=(lo[axis]-local_origin[axis])/safe_velocity
            second=(hi[axis]-local_origin[axis])/safe_velocity
            entry_components[:,axis]=np.where(parallel,-np.inf,np.minimum(first,second))
            exit_components[:,axis]=np.where(parallel,np.inf,np.maximum(first,second))
        entry=np.max(entry_components,axis=1)
        exit=np.min(exit_components,axis=1)
        outside=entry>1e-7
        distance=np.where(outside,entry,exit)
        hit=(~outside_parallel)&(exit>=np.maximum(entry,1e-7)) & (
            distance>1e-7)&(distance<depth)
        if not hit.any():
            continue
        face_entry=np.argmax(entry_components[hit],axis=1)
        face_exit=np.argmin(exit_components[hit],axis=1)
        face=np.where(outside[hit],face_entry,face_exit)
        ray_hit=local_rays[hit]
        direction=np.where(outside[hit],-1.,1.)
        local_norm=np.zeros((hit.sum(),3),dtype=float)
        local_norm[np.arange(hit.sum()),face]=(
            direction*np.sign(ray_hit[np.arange(hit.sum()),face]))
        normal[hit]=local_norm@rot.T
        material=(solid.material if solid.material_labels is None else
                  solid.material_palette[int(solid.material_labels[tuple(idx)])])
        rgb[hit]=get_material(material).rgb
        depth[hit]=distance[hit]
    return depth,normal,rgb
