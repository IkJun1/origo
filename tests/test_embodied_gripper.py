"""Identity-free short-raygrip selection and subprocess sensor/action contract."""
import numpy as np
import pytest
from systema.i_integration.demos.gripper_demo import create_gripper_scene,run_gripper_demo
from systema.i_integration.gripper import command_gripper,closest_graspable_surface
from systema.i_integration.interfaces import BodyPort
from systema.i_integration.agent_boundary import validate_action,apply_action,AgentProtocolError
from systema.connections.coupling import CoupledSimulator


def action(grip='close', force=None):
    return dict(protocol=4,kind='action',force_n_local=force or [0.,20.,0.],
                force_point_local_m=None,grip=grip,sound=None)


def test_true_voxel_surface_is_selected_without_external_object_id():
    sim=create_gripper_scene()
    w=sim.world
    found=closest_graspable_surface(w,'actor')
    assert found is not None
    assert found[1]=='tool'  # host-only observation
    assert found[0]==pytest.approx(.07,abs=1e-8)
    apply_action(BodyPort(w,'actor'),action())
    assert len(w.mechanics.grasps)==1
    assert w.mechanics.grasps[0].a=='actor'
    assert w.mechanics.grasps[0].b=='tool'


def test_opaque_voxel_body_cannot_be_grabbed_at_false_sphere_surface():
    sim=create_gripper_scene();w=sim.world
    solid=w.geometry['tool']
    b=w.mechanics.bodies['tool']
    b.position[0]+=.31  # bounding radius may overlap ray, voxels do not
    assert closest_graspable_surface(w,'actor') is None
    apply_action(BodyPort(w,'actor'),action())
    assert not w.mechanics.grasps
    # Move into proper view: a real front surface is now grippable.
    b.position[0]-=.31
    apply_action(BodyPort(w,'actor'),action())
    assert w.mechanics.grasps


def test_gripper_respects_finite_reach_then_releases():
    sim=create_gripper_scene()
    w=sim.world
    w.mechanics.bodies['tool'].position[1]+=.3
    before=w.to_dict()
    assert command_gripper(w,'actor','close') is None
    assert w.to_dict()==before
    w.mechanics.bodies['tool'].position[1]-=.3
    assert command_gripper(w,'actor','close')=='grasp:actor'
    assert command_gripper(w,'actor','hold')=='grasp:actor'
    assert command_gripper(w,'actor','open') is None
    assert not w.mechanics.grasps


def test_v4_strict_schema_never_allows_target_world_id_or_surface_force():
    with pytest.raises(AgentProtocolError,match='version-4'):
        validate_action(dict(action(),target_id='tool'))
    with pytest.raises(AgentProtocolError,match='COM'):
        validate_action(action()|dict(force_point_local_m=[0,.2,0]))
    with pytest.raises(AgentProtocolError):
        validate_action(action(grip='teleport'))


def test_gripper_acts_through_real_out_of_process_sensory_loop():
    # 30 steps, not 20: at 0.2 s the tool's recoil off the soft actor crosses zero on both engines
    # (CPU +4.3 mm, Chrono slightly negative); at 0.3 s CPU carries it 71.6 mm and Chrono 68.1 mm.
    report=run_gripper_demo(steps=30,dt=.01)
    assert report['passed']
    assert report['linked_steps']>=28
    assert report['tool_displacement_m'][1]>.0001
    assert report['grasped_body_count']==1


def test_grasp_snapshot_roundtrip_and_deterministic_replay():
    sim=create_gripper_scene()
    sim.world.use_native_mechanics('cpu')  # CPU baseline: exact checkpoint replay (Chrono restarts within K2-rereg/K3-fea limits)
    port=BodyPort(sim.world,'actor')
    apply_action(port,action())
    before=sim.to_dict()
    candidate=sim.transactional_step(.01,mechanics_substeps=4)
    assert sim.to_dict()==before
    restored=CoupledSimulator.from_dict(candidate.to_dict())
    for _ in range(10):
        candidate.step(.01,mechanics_substeps=4)
        restored.step(.01,mechanics_substeps=4)
    assert restored.to_dict()==candidate.to_dict()
