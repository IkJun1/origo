"""Finite collision geometry for an active area of the ground.

Procedural terrain becomes a triangle mesh on the analytical heights (K2-terrain); flat ground
stays a finite slab of boxes. No arbitrary-size collision world is allocated.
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

    @property
    def materials(self):
        return tuple(sorted({c.material for c in self.columns}))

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


@dataclass(frozen=True, eq=False)
class TerrainMeshPatch:
    """Right-triangle grid whose vertices lie on the analytical terrain (NUMERICS K2-terrain)."""
    bounds_xy: tuple[float, float, float, float]
    spacing_m: float
    vertices: np.ndarray            # (n, 3) world metres
    triangles: np.ndarray           # (m, 3) vertex indices, counter-clockwise seen from +z
    triangle_materials: tuple[str, ...]

    contains_body = TerrainCollisionPatch.contains_body

    @property
    def materials(self):
        return tuple(sorted(set(self.triangle_materials)))


def build_terrain_mesh_patch(terrain, bodies, *, spacing_m=.15, margin_m=12., max_vertices=120000):
    """Mesh a bounded region around the authoritative World bodies.

    Vertices are exact terrain heights; between them the surface is piecewise linear, so the
    representation error scales with spacing^2 (height) and spacing (normal). Each triangle
    takes the terrain material at its centroid.
    shortcut: 0.15 m keeps the K2-terrain targets (<=2 mm, normal <=0.015) on the W1 steep terrain
    (amplitude/cell^2 = 0.023 1/m); terrain with sharper curvature needs a smaller spacing.
    """
    spacing_m=float(spacing_m); margin_m=float(margin_m)
    if (not math.isfinite(spacing_m) or spacing_m<=0 or
        not math.isfinite(margin_m) or margin_m<3*spacing_m or
        isinstance(max_vertices,bool) or not isinstance(max_vertices,int) or max_vertices<4):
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
    if (nx+1)*(ny+1)>max_vertices:
        raise ValueError(f'terrain patch requires {(nx+1)*(ny+1)} collision vertices; '
                         'use a smaller active region or spatial partition')
    x,y=np.meshgrid(startx+np.arange(nx+1)*spacing_m,starty+np.arange(ny+1)*spacing_m,indexing='ij')
    height=terrain.sample_many(x.ravel(),y.ravel())[0]
    vertices=np.column_stack((x.ravel(),y.ravel(),height))
    i,j=np.meshgrid(np.arange(nx),np.arange(ny),indexing='ij')
    v00=(i*(ny+1)+j).ravel(); v10=v00+ny+1; v01=v00+1; v11=v10+1
    triangles=np.concatenate((np.column_stack((v00,v10,v01)),np.column_stack((v11,v01,v10)))).astype(np.int32)
    centroid=vertices[triangles].mean(axis=1)
    materials=terrain.sample_many(centroid[:,0],centroid[:,1])[3]
    return TerrainMeshPatch((startx,startx+nx*spacing_m,starty,starty+ny*spacing_m),spacing_m,
                            vertices,triangles,tuple(str(m) for m in np.ravel(materials)))


def dynamic_surface_heights(terrain):
    """Cell height fields [m] of the mobile layers (sediment, snow) that move the terrain surface."""
    out=[]
    if terrain.sediment_layer is not None:
        layer=terrain.sediment_layer
        out.append(layer.bed_m3/layer.dx**2)
    if terrain.snowpack is not None:
        snow=terrain.snowpack
        out.append(snow.swe_m3*1000./(snow.snow_density*snow.dx**2))
    return out


def surface_moved(before, after, tolerance_m):
    """True if any mobile layer changed by more than tolerance_m (the surface blends cell heights)."""
    if len(before)!=len(after) or any(a.shape!=b.shape for a,b in zip(before,after)):
        return True
    return any(float(np.abs(a-b).max())>tolerance_m for a,b in zip(before,after))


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
