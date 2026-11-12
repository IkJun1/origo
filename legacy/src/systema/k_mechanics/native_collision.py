"""Deterministic, exact occupied-voxel -> material-homogeneous box union.

This prepares native *compound collision* shapes, not a triangle-mesh solver.
Each occupied voxel belongs to exactly one axis-aligned local box, so cavities
and heterogeneous materials survive translation to a rigid native body.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class CollisionBox:
    material: str
    center: tuple[float, float, float]
    size: tuple[float, float, float]
    voxel_count: int


def voxel_collision_boxes(solid, *, max_boxes=4096):
    """Exact nonoverlapping box partition, with a bounded native shape count.

    Groups contiguous cells of the *same* material along x, then y, then z.
    Output preserves every occupied voxel, including holes and sparse cells.
    Raises instead of silently replacing complex shapes with a sphere or hull.
    """
    if isinstance(max_boxes, bool) or not isinstance(max_boxes, int) or max_boxes < 1:
        raise ValueError('max_boxes must be a positive integer')
    if not solid.occupied:
        raise ValueError('cannot register empty voxel solid')
    remaining = solid.cells.copy()
    labels = solid.material_labels
    palette = solid.material_palette
    pitch = solid.pitch
    result = []
    for index in np.argwhere(remaining):
        i, j, k = map(int, index)
        if not remaining[i, j, k]:
            continue
        label = 0 if labels is None else int(labels[i, j, k])
        nx, ny, nz = remaining.shape
        x = i + 1
        while x < nx and remaining[x, j, k] and (labels is None or labels[x, j, k] == label):
            x += 1
        y = j + 1
        while y < ny and np.all(remaining[i:x, y, k]) and (labels is None or np.all(labels[i:x, y, k] == label)):
            y += 1
        z = k + 1
        while z < nz and np.all(remaining[i:x, j:y, z]) and (labels is None or np.all(labels[i:x, j:y, z] == label)):
            z += 1
        remaining[i:x, j:y, k:z] = False
        low = solid.origin + np.array([i, j, k]) * pitch
        high = solid.origin + np.array([x, y, z]) * pitch
        result.append(CollisionBox(
            material=solid.material if labels is None else palette[label],
            center=tuple(map(float, (low + high) / 2)),
            size=tuple(map(float, high - low)),
            voxel_count=(x - i) * (y - j) * (z - k),
        ))
        if len(result) > max_boxes:
            raise ValueError(f'voxel collision needs more than {max_boxes} compound boxes')
    assert sum(b.voxel_count for b in result) == solid.occupied
    return tuple(result)
