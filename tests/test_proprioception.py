"""B/C receives body-relative sensors and can generate actual physical torque."""
import json
import numpy as np
import pytest
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.o_optics.optics import Camera
from systema.i_integration.interfaces import BodyPort
from systema.i_integration.agent_boundary import AgentProtocolError,apply_action,validate_action,encode_frame
from systema.m_matter.geometry import VoxelSolid


def setup():
    w=World(82)
    w.mechanics.ground_z=-100.
    b=w.add_body(Body('agent',(64,64,2),radius=.5))
    return w,b,BodyPort(w,'agent')


def test_opt_in_sensory_gyro_and_gravity_are_in_local_frame_only():
    w,b,p=setup()
    b.angular_velocity[:]=(0.,0.,3.)
    cam=Camera((64,62,2),(64,64,2),width=8,height=6)
    default=p.observe(cam,audio_duration=.001)
    assert default.gyro_rad_s_local is None
    assert 'gyro_rad_s_local' not in encode_frame(default)
    frame=p.observe(cam,audio_duration=.001,include_proprioception=True)
    assert np.allclose(frame.gyro_rad_s_local,(0.,0.,3.))
    assert np.allclose(frame.gravity_direction_local,(0.,0.,-1.))
    payload=encode_frame(frame)
    assert payload['gyro_rad_s_local']==[0.,0.,3.]
    assert 'position' not in payload
    b.orientation[:]=[np.cos(np.pi/4),np.sin(np.pi/4),0,0]
    rotated=p.observe(cam,audio_duration=.001,include_proprioception=True)
    assert np.allclose(rotated.gyro_rad_s_local,(0.,3.,0.),atol=1e-12)
    assert np.allclose(rotated.gravity_direction_local,(0.,-1.,0.),atol=1e-12)


def test_surface_force_generates_real_rotation_in_cpu_mechanics():
    w,b,p=setup()
    p.apply_surface_force((0.,10.,0.),(.5,0,0))
    assert np.allclose(b.torque,(0,0,5.))
    w.step_mechanics(.01,substeps=2)
    assert b.angular_velocity[2]>0
    assert np.isfinite(b.orientation).all()
    assert np.linalg.norm(b.orientation)==pytest.approx(1.,rel=1e-12)


def test_version2_action_is_strict_and_preserves_old_version1_action():
    w,b,p=setup()
    old=dict(protocol=1,kind='action',force_n=[1,0,0],sound=None)
    assert validate_action(old)=={'force_n':[1.,0.,0.],'sound':None}
    action=dict(protocol=2,kind='action',force_n=[0,10,0],
                force_point_local_m=[.5,0,0],sound=None)
    assert validate_action(action)['force_point_local_m']==[.5,0.,0.]
    apply_action(p,action)
    assert b.torque[2]==pytest.approx(5.)
    bad=dict(action,force_point_local_m=[99,0,0])
    before=w.to_dict()
    with pytest.raises(AgentProtocolError):apply_action(p,bad)
    assert w.to_dict()==before


def test_unknown_contact_surface_and_voxel_cannot_telekinetically_apply_torque():
    w,b,p=setup()
    before=w.to_dict()
    with pytest.raises(ValueError,match='surface'):
        p.apply_surface_force((0,1,0),(10,0,0))
    assert w.to_dict()==before
    solid=VoxelSolid.block((.2,.2,.2),.1,'wood')
    w.add_body(Body('block',(65,65,2)),solid)
    with pytest.raises(ValueError,match='exposed'):
        BodyPort(w,'block').apply_surface_force((1,0,0),(0,0,0))
    BodyPort(w,'block').apply_surface_force((0,10,0),(.1,0,0))
    assert w.mechanics.bodies['block'].torque[2]==pytest.approx(1.)


def test_invalid_proprioception_does_not_cross_process_boundary():
    w,b,p=setup()
    frame=p.observe(Camera(width=6,height=5),audio_duration=.001,
                    include_proprioception=True)
    frame.gyro_rad_s_local[0]=float('nan')
    with pytest.raises(ValueError,match='nonfinite'):
        encode_frame(frame)


def test_world_checkpoint_preserves_local_force_and_rotational_dynamics():
    w,b,p=setup()
    apply_action(p,dict(protocol=2,kind='action',
                        force_n=[0,4,0],force_point_local_m=[.5,0,0],sound=None))
    snapshot=w.to_dict()
    restored=World.from_dict(snapshot)
    assert restored.to_dict()==snapshot
    w.step_mechanics(.03,substeps=3)
    restored.step_mechanics(.03,substeps=3)
    assert np.array_equal(w.mechanics.bodies['agent'].angular_velocity,
                          restored.mechanics.bodies['agent'].angular_velocity)
