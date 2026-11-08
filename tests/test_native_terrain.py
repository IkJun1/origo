"""Finite native terrain patch tests; actual PyChrono tested by smoke script."""
import numpy as np
import pytest
from systema.world import World
from systema.mechanics import Body
from systema.native_terrain import build_terrain_collision_patch


def test_native_patch_bounded_deterministic_and_tracks_material():
    w=World(23);terrain=w.enable_terrain(cell_m=16,amplitude_m=3.)
    b=Body('a',[100,100,2.],radius=.2)
    first=build_terrain_collision_patch(terrain,[b],spacing_m=1.,margin_m=6)
    second=build_terrain_collision_patch(terrain,[b],spacing_m=1.,margin_m=6)
    assert first==second and len(first.columns)<400
    for c in first.columns:
        x,y,z=c.center
        assert c.size[0]==1. and c.size[1]==1.
        assert z+c.size[2]/2==pytest.approx(terrain.height(x,y))
        assert c.material==terrain.sample(x,y).material
    assert first.contains_body(b)
    b.position[0]+=6.
    assert not first.contains_body(b)


def test_large_or_invalid_terrain_patch_fails_before_native_allocation():
    w=World(31);w.enable_terrain()
    a=Body('a',[2,2,3]);b=Body('b',[1000,1000,3])
    with pytest.raises(ValueError,match='collision columns'):
        build_terrain_collision_patch(w.terrain,[a,b])
    with pytest.raises(ValueError):
        build_terrain_collision_patch(w.terrain,[])
    with pytest.raises(ValueError):
        build_terrain_collision_patch(w.terrain,[a],spacing_m=0)


def test_native_terrain_requires_declared_capability_and_keeps_cpu_on_failure():
    from systema.engines import MissingBackend
    w=World(9);w.enable_terrain()
    w.add_body(Body('ball',[4,4,3]))
    class Incomplete:
        def step(self,*args,**kwargs):pass
        def states(self):return {}
    with pytest.raises(MissingBackend,match='terrain'):
        w.use_native_mechanics('chrono',factory=lambda _:Incomplete())
    assert w.mechanics_backend=='cpu'
