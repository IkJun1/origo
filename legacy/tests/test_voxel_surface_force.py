"""Physical surface actuation on actual material voxels through BodyPort."""
import numpy as np
import pytest
from systema.m_matter.geometry import VoxelSolid
from systema.k_mechanics.mechanics import Body
from systema.w_world.world import World
from systema.i_integration.interfaces import BodyPort
from systema.k_mechanics.voxel_contacts import exposed_voxel_surface_point
from systema.i_integration.agent_boundary import apply_action


def make():
    w=World(4);w.mechanics.ground_z=-100.
    solid=VoxelSolid.block((.4,.4,.4),.1,'wood')
    b=w.add_body(Body('workpiece',(64.,64.,3.),material='wood'),solid)
    return w,b,solid,BodyPort(w,'workpiece')


def test_exposed_voxel_face_force_generates_torque():
    w,b,solid,p=make()
    p.apply_surface_force((0,10,0),(.2,0,0))
    assert np.allclose(b.force,(0,10,0))
    assert np.allclose(b.torque,(0,0,2.))
    w.step_mechanics(.01,substeps=2)
    assert np.isfinite(b.orientation).all()
    assert b.angular_velocity[2]>0.


def test_interior_and_distant_points_refused_without_mutating_world():
    w,b,solid,p=make()
    before=w.to_dict()
    for contact in [(0,0,0),(2.,0,0)]:
        with pytest.raises(ValueError,match='exposed'):
            p.apply_surface_force((0,1,0),contact)
    assert w.to_dict()==before


def test_hollow_cube_has_real_exposed_internal_surface():
    solid=VoxelSolid.block((.3,.3,.3),.1,'wood')
    cells=solid.cells.copy();cells[1,1,1]=False;solid.edit(cells=cells)
    assert exposed_voxel_surface_point(solid,(0,0,-.05))
    assert not exposed_voxel_surface_point(solid,(0,0,0))
    assert exposed_voxel_surface_point(solid,(0,0,.05))


def test_rotated_voxel_surface_action_uses_body_local_coordinates():
    w,b,solid,p=make()
    b.orientation[:]=[np.sqrt(.5),0,0,np.sqrt(.5)]
    apply_action(p,dict(protocol=2,kind='action',force_n=[10,0,0],
                        force_point_local_m=[.2,0,0],sound=None))
    assert np.allclose(b.force,(10,0,0))
    assert b.torque[2]==pytest.approx(-2.)


def test_erosion_invalidates_missing_surface_force():
    w,b,solid,p=make()
    cells=solid.cells.copy();cells[3,:,:]=False;solid.edit(cells=cells)
    with pytest.raises(ValueError,match='exposed'):
        p.apply_surface_force((0,1,0),(.2,0,0))
    p.apply_surface_force((0,1,0),(.1,0,0))
    assert b.torque[2]==pytest.approx(.1)
