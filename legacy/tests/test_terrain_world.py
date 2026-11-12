"""Real continuous terrain integration: CPU contacts, regions, hydrology, snapshots.

This is not a native collision/soil erosion/vegetation growth validation.
"""
import math
import numpy as np
import pytest
from systema.w_world.terrain import TerrainHeightfield
from systema.w_world.world import World, REGION_SIZE
from systema.k_mechanics.mechanics import Body
from systema.m_matter.geometry import VoxelSolid
from systema.connections.coupling import CoupledSimulator


def test_global_lattice_has_continuous_height_and_normal_at_region_boundaries():
    terrain=TerrainHeightfield(11,cell_m=32,amplitude_m=4)
    for boundary in (0.,32.,128.,256.,8192.):
        left=terrain.sample(boundary-1e-6,61.)
        right=terrain.sample(boundary+1e-6,61.)
        assert abs(left.height_m-right.height_m)<1e-5
        assert np.allclose(left.normal,right.normal,atol=1e-6)
        assert math.isclose(np.linalg.norm(left.normal),1.,abs_tol=1e-12)


def test_terrain_analytic_normal_matches_finite_difference():
    terrain=TerrainHeightfield(12,cell_m=18,amplitude_m=6)
    x,y=52.8,94.2
    s=terrain.sample(x,y)
    h=1e-4
    dx=(terrain.height(x+h,y)-terrain.height(x-h,y))/(2*h)
    dy=(terrain.height(x,y+h)-terrain.height(x,y-h))/(2*h)
    reference=np.array([-dx,-dy,1.])/math.sqrt(1.+dx*dx+dy*dy)
    assert np.allclose(s.normal,reference,rtol=0,atol=1e-7)
    assert abs(s.height_m)<=terrain.amplitude_m+1e-12


def test_terrain_seed_changes_shape_and_reproducible_after_snapshot():
    world=World(99)
    surface=world.enable_terrain(cell_m=20,amplitude_m=3,base_height_m=1.5)
    v=surface.sample(77.3,89.4)
    assert v==TerrainHeightfield.from_dict(surface.to_dict()).sample(77.3,89.4)
    assert v!=TerrainHeightfield(100,20,3,1.5).sample(77.3,89.4)
    world.get_region(0,0)
    region=world.get_region(1,1)
    assert region.terrain_mean==pytest.approx(surface.height(1.5*REGION_SIZE,1.5*REGION_SIZE))
    loaded=World.from_dict(world.to_dict())
    assert loaded.surface_at(77.3,89.4)==v
    assert loaded.get_region(1,1).terrain_mean==region.terrain_mean
    assert loaded.mechanics.terrain_sampler is not None


@pytest.mark.parametrize('bad', [
    dict(amplitude_m=-1),dict(cell_m=0),dict(base_height_m=float('nan'))])
def test_bad_terrain_parameters_rejected_without_mutating_world(bad):
    world=World()
    with pytest.raises(ValueError):world.enable_terrain(**bad)
    assert world.terrain is None


def test_sphere_contacts_continuous_terrain_with_correct_material_normal():
    w=World(5);t=w.enable_terrain(cell_m=64,amplitude_m=2)
    x,y=65.,66.;h=t.height(x,y)
    ball=w.add_body(Body('sphere',position=[x,y,h+.7],radius=.2,mass=2))
    for _ in range(160):
        w.step_mechanics(.01)
    assert np.isfinite(ball.position).all()
    assert abs(ball.position[2]-t.height(ball.position[0],ball.position[1])-.2)<.11
    assert w.mechanics.last_contacts
    c=w.mechanics.last_contacts[-1]
    assert c.b is None and c.material_b in ('soil','granite')
    assert c.normal[2]>.5


def test_voxel_contact_uses_occupied_cubes_not_bounding_sphere():
    w=World(7);t=w.enable_terrain(cell_m=32,amplitude_m=1.)
    x,y=64.,64.;z=t.height(x,y)
    solid=VoxelSolid.block((.2,.2,.2),.1,'wood')
    block=w.add_body(Body('block',position=[x,y,z+.6],material='wood'),solid)
    grounded=False
    for _ in range(140):
        # Any step, not the last: on Chrono a settled block sleeps and then reports no contact.
        grounded|=any(c.b is None for c in w.step_mechanics(.005))
    assert np.isfinite(block.position).all()
    assert z-.05<block.position[2]<z+.32
    assert grounded
    assert w.geometry['block'].occupied


def test_ground_legacy_default_unchanged_and_native_terrain_fails_closed():
    w=World(3,mechanics='cpu')
    assert w.surface_at(1.,2.).height_m==0.
    assert w.mechanics.terrain_sampler is None
    w.enable_terrain()
    from systema.k_mechanics.engines import MissingBackend
    with pytest.raises(MissingBackend,match='does not implement terrain'):
        w.use_native_mechanics('chrono',factory=lambda world:object())
    assert w.mechanics_backend=='cpu'
    w.disable_terrain()
    assert w.terrain is None
    assert w.mechanics.terrain_sampler is None


def test_surface_water_bed_uses_same_terrain_and_routes_volume_conservatively():
    w=World(17);terrain=w.enable_terrain(cell_m=12,amplitude_m=2.)
    sim=CoupledSimulator(w)
    bed=sim.register_terrain_water((60.,60.),(12,8),3.,initial_depth_m=0.04)
    assert bed.terrain[2,3]==pytest.approx(terrain.height(67.5,70.5))
    volume=bed.volume_m3
    for _ in range(15):bed.step(.05)
    assert bed.volume_m3==pytest.approx(volume,abs=1e-9)
    assert bed.depth.min()>=0
    saved=sim.to_dict()
    restored=CoupledSimulator.from_dict(saved)
    assert restored.world.surface_at(70,70)==w.surface_at(70,70)
    assert restored.water.volume_m3==pytest.approx(volume,abs=1e-9)


def test_water_initialization_validation_and_no_leaking_state():
    w=World(17)
    sim=CoupledSimulator(w)
    with pytest.raises(RuntimeError):sim.register_terrain_water((0,0),(4,4),1.)
    assert sim.water is None
    w.enable_terrain()
    with pytest.raises(ValueError):sim.register_terrain_water((0,0),(4,4),1.,-1.)
    with pytest.raises(ValueError):sim.register_terrain_water((0,0),(0,4),1.)
    assert sim.water is None
    sim.register_terrain_water((0,0),(4,4),1.)
    with pytest.raises(ValueError):sim.register_terrain_water((0,0),(4,4),1.)


def test_terrain_grid_outside_world_independent_of_chunk_loading_order():
    a=World(20);b=World(20)
    a.enable_terrain();b.enable_terrain()
    a.get_region(0,0);a.get_region(1,0)
    b.get_region(1,0);b.get_region(0,0)
    ta=a.terrain.grid((124.,64.),(6,5),2.)
    tb=b.terrain.grid((124.,64.),(6,5),2.)
    assert np.array_equal(ta,tb)
