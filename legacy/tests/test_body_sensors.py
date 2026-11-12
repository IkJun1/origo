"""Mounted first-person RGB does not expose body/world truth to System C."""
import numpy as np
import pytest
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.i_integration.interfaces import BodyPort
from systema.o_optics.body_sensors import mounted_camera
from systema.i_integration.agent_boundary import encode_frame
from systema.i_integration.demos.living_agent_demo import create_agent_prototype,run_agent_probe


def test_mounted_camera_is_relative_to_body_rotation_and_motion():
    w=World(12);w.mechanics.ground_z=-100.
    b=w.add_body(Body('agent',(64,64,3),radius=.3))
    before=mounted_camera(w,'agent',width=16,height=12)
    b.position[0]+=2.
    after=mounted_camera(w,'agent',width=16,height=12)
    assert np.allclose(after.position-before.position,(2,0,0))
    assert not np.allclose(after.target,before.target)
    b.orientation[:]=[np.sqrt(.5),0,0,np.sqrt(.5)]
    rotated=mounted_camera(w,'agent',width=16,height=12)
    assert not np.allclose(rotated.target-rotated.position,
                           after.target-after.position)


def test_mounted_camera_excludes_only_its_own_sphere():
    w=World(33);w.mechanics.ground_z=-100.
    b=w.add_body(Body('agent',(64,64,3),radius=.3,material='flesh'))
    w.add_body(Body('other',(64,65,3),radius=.4,material='wood'))
    cam=mounted_camera(w,'agent',width=24,height=16)
    port=BodyPort(w,'agent')
    frame=port.observe(cam,audio_duration=.002,include_proprioception=True)
    expected=cam.render([w.mechanics.bodies['other']],ground_z=-100.)
    assert np.array_equal(frame.rgb,expected)
    message=encode_frame(frame)
    assert 'body_id' not in message
    assert 'position_m' not in message
    assert 'rgb_u8_b64' in message
    assert 'gyro_rad_s_local' in message


@pytest.mark.parametrize('offset',[(float('nan'),0,0),(0,0)])
def test_mounted_camera_invalid_transform_rejected(offset):
    w=World(4)
    w.add_body(Body('agent',(64,64,3)))
    with pytest.raises(ValueError):mounted_camera(w,'agent',offset_local_m=offset)


def test_living_agent_probe_runs_real_separate_process(tmp_path):
    output=tmp_path/'agent.json'
    data=run_agent_probe(output,seed=29,steps=3,dt=.01)
    assert data['kind']=='living_agent_probe'
    assert data['zero_action_baseline']
    assert len(data['rgb_unique_colors_per_frame'])==3
    assert min(data['rgb_unique_colors_per_frame'])>2
    assert data['physical_time_s']==pytest.approx(.03)
    assert output.exists()
    assert output.with_suffix('.checkpoint.json').exists()
