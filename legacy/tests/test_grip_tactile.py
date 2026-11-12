"""Scalar gripper force feedback is consistent with mechanics, not World truth."""
import json
from pathlib import Path
import numpy as np
import pytest
from systema.i_integration.demos.gripper_demo import create_gripper_scene,run_gripper_demo
from systema.i_integration.interfaces import BodyPort,SensoryFrame
from systema.o_optics.body_sensors import mounted_camera
from systema.i_integration.agent_boundary import encode_frame
from systema.connections.coupling import CoupledSimulator


def test_tactile_sensor_is_optional_host_computed_scalar_with_no_target_id():
    sim=create_gripper_scene()
    w=sim.world
    port=BodyPort(w,'actor')
    cam=mounted_camera(w,'actor',width=16,height=12)
    old=port.observe(cam,audio_duration=.001,
                     include_proprioception=False)
    assert old.grip_load_n is None
    before=encode_frame(old)
    assert 'grip_load_n' not in before
    port.command_gripper('close')
    frame=port.observe(cam,audio_duration=.001,include_proprioception=True)
    assert frame.grip_load_n>0
    assert frame.grip_load_n==pytest.approx(w.mechanics.grasp_load_n('actor'))
    msg=encode_frame(frame)
    assert msg['grip_load_n']==pytest.approx(frame.grip_load_n)
    assert not any(k in msg for k in ('target_id','material','world_position'))
    port.command_gripper('open')
    empty=port.observe(cam,audio_duration=.001,include_proprioception=True)
    assert empty.grip_load_n==0.


def test_tactile_value_increases_with_spring_extension_and_is_read_only():
    sim=create_gripper_scene();w=sim.world
    port=BodyPort(w,'actor');port.command_gripper('close')
    before=w.to_dict()
    low=w.mechanics.grasp_load_n('actor')
    assert w.to_dict()==before
    w.mechanics.bodies['tool'].position[1]+=.03
    high=w.mechanics.grasp_load_n('actor')
    assert high>low
    snapshot=w.to_dict()
    assert w.mechanics.grasp_load_n('actor')==pytest.approx(high)
    assert w.to_dict()==snapshot


def test_tactile_invalid_sensor_value_cannot_escape_encoding():
    f=SensoryFrame(0.,np.zeros((4,4,3),dtype=np.uint8),
                   np.zeros(1),np.zeros(1),293.,grip_load_n=float('nan'))
    with pytest.raises(ValueError,match='grip_load_n'):
        encode_frame(f)


def test_feedback_agent_is_an_actual_separate_process_and_can_carry_tool():
    script=Path(__file__).resolve().parents[1]/'examples'/'agent_grip_feedback.py'
    # 30 steps, not 20: at 0.2 s the tool's recoil off the soft actor crosses zero on both engines
    # (CPU +4.3 mm, Chrono slightly negative); at 0.3 s CPU carries it 71.6 mm and Chrono 68.1 mm.
    record=run_gripper_demo(steps=30,dt=.01,agent_script=script)
    assert record['passed']
    assert record['max_body_gripper_load_n']>0
    assert record['tool_displacement_m'][1]>1e-4
    assert record['grasped_body_count']==1


def test_gripper_load_is_the_same_after_checkpoint_reload():
    sim=create_gripper_scene()
    BodyPort(sim.world,'actor').command_gripper('close')
    restored=CoupledSimulator.from_dict(sim.to_dict())
    assert restored.world.mechanics.grasp_load_n('actor')==pytest.approx(
        sim.world.mechanics.grasp_load_n('actor'))
