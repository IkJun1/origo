"""Exposed voxel-face exchange into a *local* Eulerian MAC cell grid.

Faces are discovered from occupancy and mapped through the current rigid
transform on every call.  A face contributes its entire area to the cell that
contains its *centre*; there is no sub-face clipping or geometric flame front.
This is a finite-volume coupling proxy, not a resolved wall boundary layer.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import numpy as np

from systema.m_matter.geometry import VoxelSolid
from systema.k_mechanics.mechanics import Body
from systema.k_mechanics.voxel_contacts import rotation_matrix


@dataclass(frozen=True)
class SurfaceExchangeLink:
    body_id: str
    flow_id: str
    origin_xyz: tuple[float, float, float]
    oxygen_flux_mol_m2_s: float
    release_rate_per_s: float | None = None  # None: instantaneous all available
    product_species: tuple[str, ...] = ('CO2', 'H2O')
    heat_field_id: str | None = None
    heat_fraction: float = 0.

    def to_dict(self):
        data = vars(self).copy()
        data['origin_xyz'] = list(self.origin_xyz)
        data['product_species'] = list(self.product_species)
        return data


def exposed_face_area_by_cell(body: Body, solid: VoxelSolid, shape, dx, origin_xyz):
    """Map live exposed voxel faces to MAC cell indices, reporting area [m2].

    Only faces whose midpoint falls inside the finite field are included.
    Recomputing every time means translation, rotation and voxel damage are
    reflected without keeping a stale spatial map.
    """
    shape = tuple(map(int, shape))
    origin = np.asarray(origin_xyz, dtype=float)
    if len(shape) != 3 or min(shape) < 1 or not np.isfinite(dx) or dx <= 0:
        raise ValueError('invalid spatial grid')
    if origin.shape != (3,) or not np.isfinite(origin).all():
        raise ValueError('origin must be three finite coordinates')
    xyz = np.argwhere(solid.cells)
    if len(xyz) == 0:
        return {}
    rotation = rotation_matrix(body.orientation)
    result = {}
    grid_shape = np.array(shape)
    voxel_shape = np.asarray(solid.cells.shape)
    for axis in range(3):
        for direction in (-1, 1):
            adjacent = xyz.copy()
            adjacent[:, axis] += direction
            within = np.all((adjacent >= 0) & (adjacent < voxel_shape), axis=1)
            exposed = ~within
            # Only query valid neighbor indices to avoid negative-index wrapping.
            if np.any(within):
                exposed[within] = ~solid.cells[tuple(adjacent[within].T)]
            if not np.any(exposed):
                continue
            face = xyz[exposed].astype(float) + .5
            face[:, axis] += .5 * direction
            local = solid.origin + face * solid.pitch
            world = (rotation @ local.T).T + body.position
            indices = np.floor((world - origin) / dx).astype(int)
            inside = np.all((indices >= 0) & (indices < grid_shape), axis=1)
            if not np.any(inside):
                continue
            unique, counts = np.unique(indices[inside], axis=0, return_counts=True)
            for cell, count in zip(unique, counts):
                key = tuple(int(i) for i in cell)
                result[key] = result.get(key, 0.) + int(count) * solid.pitch**2
    return result


def release_fraction(rate_per_s, dt):
    """Rate-invariant first-order emission fraction for a remaining gas pool."""
    if rate_per_s is None:
        return 1.
    if not math.isfinite(dt) or dt <= 0 or not math.isfinite(rate_per_s) or rate_per_s < 0:
        raise ValueError('invalid emission rate or duration')
    return -math.expm1(-rate_per_s * dt)
