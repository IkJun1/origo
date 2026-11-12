"""Camera uses exactly the authoritative World terrain, never an invented flat sensor floor."""
import numpy as np
import pytest
from systema.w_world.terrain import TerrainHeightfield
from systema.o_optics.optics import Camera
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.i_integration.interfaces import BodyPort


def test_batch_terrain_queries_match_scalar_global_lattice():
    terrain=TerrainHeightfield(37,cell_m=18.,amplitude_m=2.5)
    rng=np.random.default_rng(21)
    x=rng.uniform(-130.,130.,size=(12,15))
    y=rng.uniform(-130.,130.,size=(12,15))
    batch=terrain.height_many(x,y)
    scalar=np.array([[terrain.height(a,b) for a,b in zip(xx,yy)] for xx,yy in zip(x,y)])
    assert np.allclose(batch,scalar,atol=1e-12,rtol=0)
    with pytest.raises(ValueError):terrain.height_many([0.,float('nan')],[0.,1.])


def test_zero_amplitude_terrain_camera_matches_legacy_flat_ground():
    terrain=TerrainHeightfield(4,cell_m=16.,amplitude_m=0.,base_height_m=1.)
    camera=Camera((3.,-8.,3.),(3.,3.,0.),width=26,height=18)
    flat=camera.render([],ground_z=1.)
    via_terrain=camera.render([],terrain=terrain)
    assert np.array_equal(flat,via_terrain)


def test_uneven_terrain_changes_occlusion_and_shading():
    terrain=TerrainHeightfield(9,cell_m=9.,amplitude_m=3.,base_height_m=1.)
    camera=Camera((3.,-8.,5.),(3.,9.,1.),width=38,height=24)
    actual=camera.render([],terrain=terrain)
    flat=camera.render([],ground_z=1.)
    assert actual.shape==flat.shape
    assert np.count_nonzero(actual!=flat)>10


def test_world_bodyport_camera_uses_world_geometry_without_truth_labels():
    world=World(9)
    world.enable_terrain(cell_m=9.,amplitude_m=2.,base_height_m=1.)
    point=(64.,64.)
    height=world.terrain.height(*point)
    world.add_body(Body('observer',[point[0],point[1],height+1.7],radius=.1))
    sensor=BodyPort(world,'observer')
    camera=Camera((64.,59.,height+2.2),(64.,72.,height+.2),width=24,height=16)
    frame=sensor.observe(camera,audio_duration=.002,audio_sample_rate=2000)
    expected=camera.render(world.mechanics.bodies.values(),terrain=world.terrain)
    assert np.array_equal(frame.rgb,expected)
    assert 'terrain' not in vars(frame)


def test_underground_camera_fails_explicitly():
    terrain=TerrainHeightfield(5,amplitude_m=0.,base_height_m=4.)
    camera=Camera((0,-2,2),(0,0,3),width=4,height=4)
    with pytest.raises(ValueError,match='below procedural terrain'):
        camera.render([],terrain=terrain)
