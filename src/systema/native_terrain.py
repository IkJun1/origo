"""Finite, explicit collision tiles for an active area of the procedural terrain.

Chrono 10 NSC supports static unions of boxes. These columns approximate
the smooth ground with a bounded stair-step surface, without silently
substituting a flat floor. No arbitrary-size collision world is allocated.
"""
from __future__ import annotations
from dataclasses import dataclass
import math
import numpy as np


@dataclass(frozen=True)
class TerrainColumn:
    center: tuple[float, float, float]
    size: tuple[float, float, float]
    material: str


@dataclass(frozen=True)
class TerrainCollisionPatch:
    bounds_xy: tuple[float, float, float, float]
    bottom_z: float
    spacing_m: float
    columns: tuple[TerrainColumn, ...]

    def contains_body(self, body, horizon_s=0., *, safety_m=2.):
        """Conservatively check horizontal body footprint and velocity horizon."""
        t=float(horizon_s)
        if not math.isfinite(t) or t<0:
            raise ValueError('invalid terrain prediction horizon')
        x,y=map(float,body.position[:2])
        vxy=np.asarray(body.velocity[:2],float)
        radius=float(body.radius)+safety_m
        if not np.isfinite(vxy).all() or not math.isfinite(radius):
            raise ValueError('nonfinite native body prediction')
        lo_x,hi_x,lo_y,hi_y=self.bounds_xy
        return (lo_x+radius<=min(x,x+vxy[0]*t) and
                max(x,x+vxy[0]*t)<=hi_x-radius and
                lo_y+radius<=min(y,y+vxy[1]*t) and
                max(y,y+vxy[1]*t)<=hi_y-radius)


def build_terrain_collision_patch(terrain, bodies, *,
                                  spacing_m=1., margin_m=12.,
                                  max_columns=2304, depth_m=10.):
    """Sample a bounded region around the authoritative World bodies.

    All columns share the same bottom plane but have independent, material-
    aware top surfaces. Each column exactly covers its horizontal grid cell;
    its top is an approximation to the analytical TerrainHeightfield.
    """
    spacing_m=float(spacing_m); margin_m=float(margin_m)
    if (not math.isfinite(spacing_m) or spacing_m<=0 or
        not math.isfinite(margin_m) or margin_m<3*spacing_m or
        not math.isfinite(float(depth_m)) or depth_m<=0 or
        isinstance(max_columns,bool) or not isinstance(max_columns,int)
        or max_columns<1):
        raise ValueError('invalid native terrain patch parameters')
    bodies=tuple(bodies)
    if not bodies:
        raise ValueError('native terrain needs at least one active body')
    for b in bodies:
        if (not np.isfinite(b.position).all() or
            not math.isfinite(float(b.radius)) or b.radius<=0):
            raise ValueError('invalid native terrain body geometry')
    lowx=min(float(b.position[0])-b.radius for b in bodies)-margin_m
    highx=max(float(b.position[0])+b.radius for b in bodies)+margin_m
    lowy=min(float(b.position[1])-b.radius for b in bodies)-margin_m
    highy=max(float(b.position[1])+b.radius for b in bodies)+margin_m
    startx=math.floor(lowx/spacing_m)*spacing_m
    starty=math.floor(lowy/spacing_m)*spacing_m
    nx=math.ceil((highx-startx)/spacing_m)
    ny=math.ceil((highy-starty)/spacing_m)
    if nx*ny>max_columns:
        raise ValueError(f'terrain patch requires {nx*ny} collision columns; '
                         'use a smaller active region or spatial partition')
    samples=[]
    for i in range(nx):
        row=[]
        for j in range(ny):
            x=startx+(i+.5)*spacing_m
            y=starty+(j+.5)*spacing_m
            surface=terrain.sample(x,y)
            row.append((x,y,surface.height_m,surface.material))
        samples.extend(row)
    floor_z=min(sample[2] for sample in samples)-float(depth_m)
    columns=[]
    for x,y,z,material in samples:
        height=z-floor_z
        columns.append(TerrainColumn((x,y,(z+floor_z)*.5),
                                     (spacing_m,spacing_m,height),material))
    return TerrainCollisionPatch((startx,startx+nx*spacing_m,
                                  starty,starty+ny*spacing_m),
                                 floor_z,spacing_m,tuple(columns))


def build_flat_ground_patch(bodies, ground_z, material, *, margin_m=12., depth_m=10.):
    """One bounded slab under the active bodies for a flat World ground.

    Bullet box-sphere contact on a world-sized 1 m slab (8192 m wide) lost the ball
    by up to 0.1 m; a local slab is exact to ~1e-7 m and is rebuilt when a body leaves.
    """
    bodies=tuple(bodies)
    if not bodies:
        raise ValueError('native ground needs at least one active body')
    lowx=min(float(b.position[0])-b.radius for b in bodies)-margin_m
    highx=max(float(b.position[0])+b.radius for b in bodies)+margin_m
    lowy=min(float(b.position[1])-b.radius for b in bodies)-margin_m
    highy=max(float(b.position[1])+b.radius for b in bodies)+margin_m
    floor_z=float(ground_z)-depth_m
    column=TerrainColumn(((lowx+highx)/2,(lowy+highy)/2,float(ground_z)-depth_m/2),
                         (highx-lowx,highy-lowy,depth_m),material)
    return TerrainCollisionPatch((lowx,highx,lowy,highy),floor_z,max(highx-lowx,highy-lowy),(column,))
