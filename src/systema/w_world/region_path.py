"""Bounded deterministic straight-chord estimate of chunk-boundary crossings.

The caller provides real measured substep endpoints. The inferred line
between endpoints is not continuous collision detection or a measured path.
"""
from __future__ import annotations

import math

REGION_SIZE_M = 128.
WORLD_CHUNKS = 64


def trace_region_chord(start_xy, end_xy, start_region, end_region):
    """Ordered (from, to, fraction) intersections in the endpoint chord.

    Fractions are spatial interpolation parameters, not collision times.
    A grid-corner tie advances both axes (no invented side region).
    """
    if start_region == end_region:
        return []
    x0, y0 = (float(v) for v in start_xy)
    x1, y1 = (float(v) for v in end_xy)
    if not all(math.isfinite(v) for v in (x0, y0, x1, y1)):
        raise ValueError('nonfinite body movement endpoints')
    dx, dy = x1-x0, y1-y0
    ix, iy = start_region
    ex, ey = end_region
    sx = 1 if dx > 0 else -1 if dx < 0 else 0
    sy = 1 if dy > 0 else -1 if dy < 0 else 0
    tx = (((ix+1)*REGION_SIZE_M-x0)/dx if sx > 0 else
          (ix*REGION_SIZE_M-x0)/dx if sx < 0 else math.inf)
    ty = (((iy+1)*REGION_SIZE_M-y0)/dy if sy > 0 else
          (iy*REGION_SIZE_M-y0)/dy if sy < 0 else math.inf)
    inc_x = REGION_SIZE_M/abs(dx) if sx else math.inf
    inc_y = REGION_SIZE_M/abs(dy) if sy else math.inf
    transitions = []
    for _ in range(2*(WORLD_CHUNKS-1)):
        prior = (ix, iy)
        if math.isclose(tx, ty, rel_tol=1e-12, abs_tol=1e-14):
            fraction = min(tx, ty)
            ix += sx
            iy += sy
            tx += inc_x
            ty += inc_y
        elif tx < ty:
            fraction = tx
            ix += sx
            tx += inc_x
        else:
            fraction = ty
            iy += sy
            ty += inc_y
        if (not 0 <= ix < WORLD_CHUNKS or not 0 <= iy < WORLD_CHUNKS or
                not -1e-12 <= fraction <= 1+1e-12):
            raise ValueError('body movement chord exceeds World bounds')
        transitions.append((prior, (ix, iy), float(min(1., max(0., fraction)))))
        if (ix, iy) == (ex, ey):
            return transitions
    raise ValueError('bounded chunk traversal did not reach final region')
