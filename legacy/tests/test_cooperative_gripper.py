"""Two independent agents grasp one body; no ghost momentum or object IDs."""
import numpy as np
import pytest
from systema.i_integration.demos.cooperative_gripper import create_cooperative_world,run_cooperative_grip
from systema.i_integration.gripper import closest_graspable_surface
from systema.i_integration.interfaces import BodyPort
from systema.connections.coupling import CoupledSimulator


def test_two_body_relative_sensors_see_shared_surface_from_opposite_sides():
    sim=create_cooperative_world()
    w=sim.world
    left=closest_graspable_surface(w,'actor_left')
    right=closest_graspable_surface(w,'actor_right')
    assert left and right
    assert left[1]=='shared_tool' and right[1]=='shared_tool'
    assert left[0]==pytest.approx(.06,abs=1e-8)
    assert right[0]==pytest.approx(.06,abs=1e-8)


def test_two_actor_grasps_share_one_authoritative_rigid_object():
    sim=create_cooperative_world()
    w=sim.world
    BodyPort(w,'actor_left').command_gripper('close')
    BodyPort(w,'actor_right').command_gripper('close')
    assert len(w.mechanics.grasps)==2
    assert {g.b for g in w.mechanics.grasps}=={'shared_tool'}
    assert w.mechanics.grasp_load_n('actor_left')>0
    assert w.mechanics.grasp_load_n('actor_right')>0
    record=sim.to_dict()
    copy=CoupledSimulator.from_dict(record)
    assert copy.to_dict()==record
    # Releasing a single hand does not cut the other actor's constraint.
    BodyPort(w,'actor_left').command_gripper('open')
    assert len(w.mechanics.grasps)==1
    assert w.mechanics.grasps[0].a=='actor_right'


def test_simultaneous_physical_actions_conserve_momentum_up_to_motor_impulse():
    data=run_cooperative_grip(steps=25,dt=.01)
    assert data['passed']
    assert data['grasp_count']==2
    assert data['two_grip_steps']>=23
    assert data['object_displacement_m'][1]>1e-4
    assert data['total_momentum_error_kg_m_s']<1e-6
    assert data['max_left_sensor_load_n']>0
    assert data['max_right_sensor_load_n']>0


def test_oversized_command_cannot_invent_third_physical_link():
    sim=create_cooperative_world()
    w=sim.world
    port=BodyPort(w,'actor_left')
    first=port.command_gripper('close')
    again=port.command_gripper('close')
    assert first==again
    assert len(w.mechanics.grasps)==1


def test_world_original_is_unchanged_by_clone_with_two_grippers():
    sim=create_cooperative_world()
    w=sim.world
    BodyPort(w,'actor_left').command_gripper('close')
    BodyPort(w,'actor_right').command_gripper('close')
    snapshot=sim.to_dict()
    candidate=sim.transactional_step(.01,mechanics_substeps=4)
    assert sim.to_dict()==snapshot
    assert len(candidate.world.mechanics.grasps)==2


def test_rotated_agent_hits_exact_voxel_minimum_face_with_roundoff():
    from systema.k_mechanics.voxel_contacts import exposed_voxel_surface_point
    sim=create_cooperative_world()
    solid=sim.world.geometry['shared_tool']
    # The regression was caused by float subtraction of two ~64 m world
    # coordinates, producing -0.10000000000000142 on an actual face.
    assert exposed_voxel_surface_point(solid,(0.,-.10000000000000142,0.))
    assert exposed_voxel_surface_point(solid,(0., .10000000000000142,0.))
    assert not exposed_voxel_surface_point(solid,(0.,-.101,0.))
    assert not exposed_voxel_surface_point(solid,(0., .101,0.))
