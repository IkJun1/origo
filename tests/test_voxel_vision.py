"""RGB sensing must follow material-bearing occupied voxel geometry."""
import numpy as np
import pytest
from systema.o_optics.optics import Camera
from systema.o_optics.voxel_vision import cast_voxel_rays
from systema.m_matter.geometry import VoxelSolid
from systema.k_mechanics.mechanics import Body
from systema.w_world.world import World
from systema.i_integration.interfaces import BodyPort
from systema.m_matter.materials import get_material


def test_no_spherical_rgb_fallback_for_empty_space_inside_bounding_radius():
    solid=VoxelSolid.block((.1,.1,1.),.1,'wood')
    body=Body('column',(0.,0.,1.),radius=.9,material='wood')
    camera=Camera((0.,-3.,1.),(0.,0.,1.),width=64,height=48)
    sphere=camera.render([body],ground_z=-100)
    accurate=camera.render([body],ground_z=-100,geometry={'column':solid})
    background=camera.render([],ground_z=-100)
    # Shape is a narrow standing pillar, not a sphere covering much of frame.
    sphere_pixels=np.any(sphere!=background,axis=2).sum()
    voxel_pixels=np.any(accurate!=background,axis=2).sum()
    assert sphere_pixels>voxel_pixels*3
    assert voxel_pixels>0


def test_multimaterial_voxels_have_independent_visible_colors():
    grid=np.empty((2,1,1),dtype=object)
    grid[0,0,0]='wood'
    grid[1,0,0]='granite'
    solid=VoxelSolid.from_material_grid(grid,.5)
    body=Body('two',(0,0,1),material='wood')
    # Rays parallel -Y see both front-facing cells without shading variation.
    origin=np.array((0.,-3.,1.))
    rays=np.array([[-.25,3.,0.],[.25,3.,0.]],dtype=float)
    rays/=np.linalg.norm(rays,axis=1,keepdims=True)
    depth,norm,rgb=cast_voxel_rays(origin,rays,body,solid)
    assert np.all(np.isfinite(depth))
    assert {tuple(x) for x in rgb}=={get_material('wood').rgb,get_material('granite').rgb}


def test_unoccupied_hole_is_not_rendered_and_erosion_updates_image():
    solid=VoxelSolid.block((.3,.1,.1),.1,'wood')
    body=Body('bar',(0,0,1),material='wood')
    camera=Camera((0,-2,1),(0,0,1),width=101,height=61)
    initial=camera.render([body],ground_z=-100,geometry={'bar':solid})
    cells=solid.cells.copy();cells[1,0,0]=False;solid.edit(cells=cells)
    with pytest.raises(RuntimeError,match='stale geometry'):
        camera.render([body],ground_z=-100,geometry={'bar':solid})
    body.geometry_revision=solid.revision     # what World.refresh_body_geometry does
    cut=camera.render([body],ground_z=-100,geometry={'bar':solid})
    assert np.count_nonzero(initial!=cut)>0


def test_rotating_voxel_body_changes_rgb_silhouette():
    solid=VoxelSolid.block((.6,.1,.1),.1,'wood')
    b=Body('bar',(0,0,1),material='wood')
    cam=Camera((0,-2,1),(0,0,1),width=61,height=41)
    before=cam.render([b],ground_z=-100,geometry={'bar':solid})
    b.orientation=np.array((np.cos(np.pi/4),0,0,np.sin(np.pi/4)))
    after=cam.render([b],ground_z=-100,geometry={'bar':solid})
    assert np.count_nonzero(before!=after)>0


def test_camera_uses_nearest_voxel_occluder_not_body_iteration_order():
    front=Body('front',(0,-1,1),material='wood')
    back=Body('back',(0,1,1),material='granite')
    geo={'front':VoxelSolid.block((.8,.8,.8),.2,'wood'),
         'back':VoxelSolid.block((.8,.8,.8),.2,'granite')}
    cam=Camera((0,-4,1),(0,2,1),width=21,height=17)
    first=cam.render([front,back],ground_z=-100,geometry=geo)
    second=cam.render([back,front],ground_z=-100,geometry=geo)
    assert np.array_equal(first,second)


def test_bodyport_uses_actual_world_voxel_geometry():
    w=World(22)
    w.mechanics.ground_z=-100
    solid=VoxelSolid.block((.1,.1,1.),.1,'wood')
    w.add_body(Body('pillar',(64,64,1),material='wood'),solid)
    w.add_body(Body('viewer',(64,61,1),radius=.1))
    cam=Camera((64,60,1),(64,64,1),width=45,height=35)
    observed=BodyPort(w,'viewer').observe(cam,audio_duration=.001).rgb
    actual=cam.render(w.mechanics.bodies.values(),ground_z=-100,geometry=w.geometry)
    false_sphere=cam.render(w.mechanics.bodies.values(),ground_z=-100)
    assert np.array_equal(observed,actual)
    assert not np.array_equal(observed,false_sphere)


def test_large_surface_uses_lattice_traversal_without_sphere_fallback():
    solid=VoxelSolid.block((17,17,.1),.1,'wood')
    body=Body('slab',(0,0,1),material='wood')
    distance,normals,rgb=cast_voxel_rays(
        (0,-20,1),np.array([[0,1,0],[0,-1,0.]]),body,solid)
    assert np.isfinite(distance[0])
    assert not np.isfinite(distance[1])
    assert tuple(rgb[0])==get_material('wood').rgb
