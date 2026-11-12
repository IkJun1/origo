"""Finite-resolution collision queries for occupancy-based solids.

Each occupied voxel is a real oriented cube, not an encompassing sphere.  This
is a reference narrow phase: ground/terrain contacts return a reduced patch of
penetrating cube corners; body pairs still return one representative point.
Neither is continuous collision detection.
Broadphase and interface use bounding spheres, but *never* use the sphere as a
fallback collision shape for registered voxel solids.
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree


def rotation_matrix(quaternion):
    """Local -> world, unit quaternion [w,x,y,z]."""
    w, x, y, z = quaternion
    return np.array([
        [1 - 2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
        [2*(x*y+z*w), 1 - 2*(x*x+z*z), 2*(y*z-x*w)],
        [2*(x*z-y*w), 2*(y*z+x*w), 1 - 2*(x*x+y*y)],
    ], dtype=float)


def boundary_centers(solid):
    """Occupied cells exposed on any of the six faces (including cavities)."""
    # Revisional cache: the grid can contain millions of cells, while only the
    # exposed surface participates in this reference narrowphase.
    cache=getattr(solid,'_boundary_indices_cache',None)
    if cache is None or cache[0]!=solid.revision:
        eroded=ndimage.binary_erosion(solid.cells,structure=ndimage.generate_binary_structure(3,1),border_value=0)
        indices=np.argwhere(solid.cells & ~eroded)
        solid._boundary_indices_cache=(solid.revision,indices)
    else:
        indices=cache[1]
    return solid.origin+(indices+.5)*solid.pitch


def world_centers(body, solid):
    return boundary_centers(solid) @ rotation_matrix(body.orientation).T + body.position


TOUCH_M = 1e-9  # same touching tolerance as mechanics.TOUCH_M
_CORNER_BITS = np.array([[i, j, k] for i in (0, 1) for j in (0, 1) for k in (0, 1)])


def boundary_corners(solid):
    """Unique lattice corners of exposed cells in local coordinates (cached per revision)."""
    cache = getattr(solid, '_boundary_corner_cache', None)
    if cache is None or cache[0] != solid.revision:
        boundary_centers(solid)
        cells = solid._boundary_indices_cache[1]
        lattice = np.unique((cells[:, None, :] + _CORNER_BITS[None]).reshape(-1, 3), axis=0)
        solid._boundary_corner_cache = (solid.revision, lattice)
    else:
        lattice = cache[1]
    return solid.origin + lattice*solid.pitch


def _reduce_patch(points, depths, ups, limit_directions=8):
    """Keep the deepest point and the in-plane extremes, so the support polygon survives."""
    deepest = int(np.argmax(depths))
    if len(points) <= 4:
        return np.arange(len(points))
    up = ups[deepest]
    t1 = np.cross(up, [1., 0., 0.] if abs(up[0]) < .9 else [0., 1., 0.])
    t1 /= np.linalg.norm(t1)
    t2 = np.cross(up, t1)
    angles = np.arange(limit_directions)*(2*np.pi/limit_directions)
    directions = np.cos(angles)[:, None]*t1 + np.sin(angles)[:, None]*t2
    # A small turn breaks ties along straight edges toward a corner, not an edge midpoint.
    skewed = np.cos(angles + 1e-3)[:, None]*t1 + np.sin(angles + 1e-3)[:, None]*t2
    extremes = np.argmax((points - points[deepest]) @ skewed.T, axis=0)
    return np.unique(np.append(extremes, deepest))


def ground_patch(body, solid, height, material):
    """Penetrating cube corners against z=height: (depths, points, ups, ground materials) or None."""
    corners = boundary_corners(solid) @ rotation_matrix(body.orientation).T + body.position
    depths = height - corners[:, 2]
    inside = depths > -TOUCH_M
    if not inside.any():
        return None
    points, depths = corners[inside], depths[inside]
    ups = np.tile([0., 0., 1.], (len(points), 1))
    keep = _reduce_patch(points, depths, ups)
    return depths[keep], points[keep], ups[keep], [material]*len(keep)


def voxel_sphere_contact(box_body, solid, sphere_body):
    """Return (depth, n, point) with normal from voxel body to sphere body."""
    centers = boundary_centers(solid)
    if not len(centers):
        return None
    rot = rotation_matrix(box_body.orientation)
    sphere_local = rot.T @ (sphere_body.position - box_body.position)
    half = solid.pitch / 2
    closest = np.clip(sphere_local - centers, -half, half) + centers
    delta = sphere_local - closest
    squared = np.sum(delta**2, axis=1)
    candidates = np.flatnonzero(squared < sphere_body.radius**2)
    if not len(candidates):
        return None
    # Select the shallowest actual surface overlap, rather than the deepest
    # intersecting cube in a thick wall; handle sphere centres inside a cube.
    choices = []
    for i in candidates:
        distance = float(np.sqrt(squared[i]))
        if distance > 1e-12:
            normal = delta[i] / distance
            depth = sphere_body.radius - distance
            point = closest[i]
        else:
            to_face = half - np.abs(sphere_local - centers[i])
            axis = int(np.argmin(to_face))
            normal = np.zeros(3)
            normal[axis] = 1. if sphere_local[axis] >= centers[i, axis] else -1.
            depth = sphere_body.radius + float(to_face[axis])
            point = sphere_local.copy()
            point[axis] = centers[i, axis] + half * normal[axis]
        choices.append((depth, rot @ normal, box_body.position + rot @ point))
    return min(choices, key=lambda c: c[0])


def _box_pair(center_a, rot_a, half_a, center_b, rot_b, half_b):
    """15-axis separating-axis test for two oriented cubes; one contact sample."""
    delta = center_b - center_a
    axes = [rot_a[:,i] for i in range(3)] + [rot_b[:,i] for i in range(3)]
    axes += [np.cross(rot_a[:,i], rot_b[:,j]) for i in range(3) for j in range(3)]
    best_depth = float('inf')
    best_axis = None
    for axis in axes:
        length = float(np.linalg.norm(axis))
        if length < 1e-9:
            continue
        axis = axis / length
        r_a = half_a * np.abs(rot_a.T @ axis).sum()
        r_b = half_b * np.abs(rot_b.T @ axis).sum()
        penetration = float(r_a + r_b - abs(delta @ axis))
        if penetration <= 1e-12:
            return None
        if penetration < best_depth:
            best_depth = penetration
            best_axis = axis if delta @ axis >= 0 else -axis
    # Approximate a contact midpoint between opposing support faces.
    a_offset = np.where(np.abs(rot_a.T @ best_axis) > .5, np.sign(rot_a.T @ best_axis) * half_a, 0.)
    b_offset = np.where(np.abs(rot_b.T @ best_axis) > .5, -np.sign(rot_b.T @ best_axis) * half_b, 0.)
    point = (center_a + rot_a @ a_offset + center_b + rot_b @ b_offset) / 2
    return best_depth, best_axis, point


def voxel_voxel_contact(a, solid_a, b, solid_b, max_candidates=100_000):
    """Return an approximate contact from A to B, or None for no overlap.

    cKDTree prefiltering avoids quadratic cell-pair iteration for sparse solids;
    exceeding the budget raises instead of silently substituting a fake
    bounding-sphere collision for large deformable geometries.
    """
    ca = world_centers(a, solid_a)
    cb = world_centers(b, solid_b)
    if not len(ca) or not len(cb):
        return None
    ra, rb = rotation_matrix(a.orientation), rotation_matrix(b.orientation)
    ha, hb = solid_a.pitch / 2, solid_b.pitch / 2
    search_radius = np.sqrt(3) * (ha + hb) * (1 + 1e-10)
    tree = cKDTree(cb)
    count = 0
    best = None
    for i, center in enumerate(ca):
        for j in tree.query_ball_point(center, search_radius):
            count += 1
            if count > max_candidates:
                raise RuntimeError('voxel narrowphase candidate budget exceeded; use smaller objects or a native mesh solver')
            contact = _box_pair(center, ra, ha, cb[j], rb, hb)
            if contact is not None and (best is None or contact[0] > best[0]):
                best = contact
    return best


def voxel_displaced_volume(body, solid, water_level):
    """Submerged volume of occupied cubes under a horizontal water plane.

    Projected cube height is exact; linear partial-fill is an explicitly
    approximate approximation for rotated cubes. No hydrodynamic forces or
    free-surface displacement back to the water grid are solved here.
    """
    if not solid.occupied:return 0.
    rot=rotation_matrix(body.orientation)
    projected=solid.positions() @ rot[2] + body.position[2]
    half_height=solid.pitch/2 * np.abs(rot[2]).sum()
    fraction=np.clip((water_level-projected+half_height)/(2*half_height),0,1)
    return float(np.sum(fraction)*solid.cell_volume)


def terrain_ground_patch(body, solid, sampler):
    """Penetrating cube corners of an oriented voxel solid on smooth terrain.

    Each corner is tested against the terrain tangent plane at its own XY; curvature
    within one pitch is an explicit resolution limit. Returns
    (depths, points, upward normals, ground materials) or None.
    """
    corners = boundary_corners(solid) @ rotation_matrix(body.orientation).T + body.position
    if len(corners) > 100_000:
        raise RuntimeError('terrain voxel contact surface budget exceeded')
    found = []
    for corner in corners:
        sample = sampler(float(corner[0]), float(corner[1]))
        normal = np.asarray(sample.normal, dtype=float)
        depth = float((sample.height_m - corner[2])*normal[2])
        if depth > -TOUCH_M:
            found.append((depth, corner, normal, sample.material))
    if not found:
        return None
    depths = np.array([f[0] for f in found])
    points = np.array([f[1] for f in found])
    ups = np.array([f[2] for f in found])
    keep = _reduce_patch(points, depths, ups)
    return depths[keep], points[keep], ups[keep], [found[i][3] for i in keep]


def exposed_voxel_surface_point(solid, local_point, *, tolerance_m=None):
    """Validate a point against actual occupied cubes' outward/void faces.

    Inspect at most the 2x2x2 cells adjacent to a candidate surface point.
    Faces shared by two occupied voxels are not exposed. Internal air
    cavities may expose faces, but physical reachability is not checked.
    """
    p=np.asarray(local_point,dtype=float)
    if p.shape!=(3,) or not np.all(np.isfinite(p)):
        raise ValueError('contact point must be a finite local XYZ')
    if not solid.occupied:
        return False
    pitch=float(solid.pitch)
    tol=(max(1e-9,pitch*1e-7) if tolerance_m is None else float(tolerance_m))
    if not np.isfinite(tol) or tol<0 or tol>=pitch*.01:
        raise ValueError('invalid surface coordinate tolerance')
    pos=(p-solid.origin)/pitch
    # Ray intersections may land just OUTSIDE a cube at its minimum face
    # (-0.10000000000000142 instead of -0.1). Using floor directly in
    # that case chooses cell -1 and never inspects occupied cell 0.
    # Snap only coordinates within the explicit geometric tolerance to
    # an exact integer plane, then inspect both adjacent cells.
    nearest=np.rint(pos)
    pos=np.where(np.abs(pos-nearest)<=tol/pitch,nearest,pos)
    low=np.floor(pos).astype(int)
    shape=np.asarray(solid.cells.shape,dtype=int)
    for i in (low[0]-1,low[0]):
        for j in (low[1]-1,low[1]):
            for k in (low[2]-1,low[2]):
                idx=np.asarray([i,j,k],dtype=int)
                if np.any(idx<0) or np.any(idx>=shape) or not solid.cells[tuple(idx)]:
                    continue
                lo=solid.origin+idx*pitch
                hi=lo+pitch
                if np.any(p<lo-tol) or np.any(p>hi+tol):
                    continue
                for axis in range(3):
                    for direction in (-1,1):
                        face=lo[axis] if direction<0 else hi[axis]
                        if abs(p[axis]-face)>tol:continue
                        adjacent=idx.copy()
                        adjacent[axis]+=direction
                        if (np.any(adjacent<0) or np.any(adjacent>=shape)
                            or not solid.cells[tuple(adjacent)]):
                            return True
    return False
