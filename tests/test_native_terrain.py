"""Finite native terrain mesh patch tests; Chrono contact accuracy is K2-terrain."""
import numpy as np
import pytest
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.k_mechanics.native_terrain import build_terrain_mesh_patch


def test_native_patch_bounded_deterministic_and_tracks_material():
    w=World(23,mechanics='cpu');terrain=w.enable_terrain(cell_m=16,amplitude_m=3.)
    b=Body('a',[100,100,2.],radius=.2)
    first=build_terrain_mesh_patch(terrain,[b],spacing_m=1.,margin_m=6)
    second=build_terrain_mesh_patch(terrain,[b],spacing_m=1.,margin_m=6)
    assert np.array_equal(first.vertices,second.vertices) and np.array_equal(first.triangles,second.triangles)
    assert first.triangle_materials==second.triangle_materials and len(first.vertices)<400
    for x,y,z in first.vertices:
        assert z==terrain.height(x,y)
    centroid=first.vertices[first.triangles].mean(axis=1)
    assert all(m==terrain.sample(x,y).material for (x,y,_),m in zip(centroid,first.triangle_materials))
    edges=first.vertices[first.triangles]
    assert (np.cross(edges[:,1]-edges[:,0],edges[:,2]-edges[:,0])[:,2]>0).all()   # faces up
    assert first.contains_body(b)
    b.position[0]+=6.
    assert not first.contains_body(b)


def test_large_or_invalid_terrain_patch_fails_before_native_allocation():
    w=World(31,mechanics='cpu');w.enable_terrain()
    a=Body('a',[2,2,3]);b=Body('b',[1000,1000,3])
    with pytest.raises(ValueError,match='collision vertices'):
        build_terrain_mesh_patch(w.terrain,[a,b])
    with pytest.raises(ValueError):
        build_terrain_mesh_patch(w.terrain,[])
    with pytest.raises(ValueError):
        build_terrain_mesh_patch(w.terrain,[a],spacing_m=0)


def test_native_terrain_requires_declared_capability_and_keeps_cpu_on_failure():
    from systema.k_mechanics.engines import MissingBackend
    w=World(9,mechanics='cpu');w.enable_terrain()
    w.add_body(Body('ball',[4,4,3]))
    class Incomplete:
        def step(self,*args,**kwargs):pass
        def states(self):return {}
    with pytest.raises(MissingBackend,match='terrain'):
        w.use_native_mechanics('chrono',factory=lambda _:Incomplete())
    assert w.mechanics_backend=='cpu'
