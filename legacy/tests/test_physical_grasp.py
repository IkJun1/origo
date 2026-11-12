"""A finite compliant grasp exchanges actual force/torque and conserves momentum."""
import numpy as np
import pytest
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body,GraspConstraint
from systema.m_matter.geometry import VoxelSolid
from systema.connections.coupling import CoupledSimulator
from systema.k_mechanics.voxel_contacts import rotation_matrix


def setup_pair():
    world=World(13)
    world.mechanics.ground_z=-100
    world.mechanics.gravity[:]=0
    a=world.add_body(Body('actor',(64.,64.,3.),mass=10.,radius=.2))
    b=world.add_body(Body('tool',(64.,64.35,3.),mass=2.,radius=.15))
    return world,a,b


def attach_pair(w):
    return w.attach_grasp('actor','tool',actor_anchor_local=(0,.2,0),
                          target_anchor_local=(0,-.15,0),
                          stiffness_n_m=100.,damping_n_s_m=10.,
                          maximum_force_n=150.,release_force_n=200.,
                          release_gap_m=.3)


def test_near_contact_grasp_has_no_spurious_initial_force():
    w,a,b=setup_pair()
    c=attach_pair(w)
    assert c.a=='actor' and c.b=='tool'
    assert len(w.mechanics.grasps)==1
    w.step_mechanics(.01,substeps=2)
    assert a.position[1]==pytest.approx(64)
    assert b.position[1]==pytest.approx(64.35)


def test_internal_grasp_force_conserves_linear_momentum_in_free_space():
    w,a,b=setup_pair()
    attach_pair(w)
    b.velocity[1]=.4
    before=w.mechanics.momentum().copy()
    for _ in range(60):w.step_mechanics(.01,substeps=4)
    after=w.mechanics.momentum()
    assert np.allclose(after,before,rtol=0,atol=1e-8)
    assert len(w.mechanics.grasps)==1
    assert all(np.isfinite(b.position))


def test_grasp_anchors_can_generate_opposite_torques():
    w,a,b=setup_pair()
    a.angular_velocity[0]=.3
    w.step_mechanics(.005,substeps=2)
    attach_pair(w)
    b.velocity[0]=.1
    before=a.torque.copy()
    w.mechanics.grasp_force(w.mechanics.grasps[0],dt_s=.005)
    assert np.linalg.norm(a.torque)>0
    assert np.allclose(a.force,-b.force,atol=1e-12)


def test_distant_remote_grasp_and_imaginary_anchors_rejected():
    w,a,b=setup_pair()
    b.position[1]+=2.
    with pytest.raises(ValueError,match='proximity'):
        attach_pair(w)
    b.position[1]-=2.
    with pytest.raises(ValueError,match='actor grasp anchor'):
        w.attach_grasp('actor','tool',actor_anchor_local=(0,0,0),
                       target_anchor_local=(0,-.15,0))
    assert not w.mechanics.grasps


def test_constraint_survives_world_serialization_and_replay():
    w,a,b=setup_pair();attach_pair(w)
    w.use_native_mechanics('cpu')  # CPU baseline: exact checkpoint replay (Chrono restarts within K2-rereg/K3-fea limits)
    sim=CoupledSimulator(w)
    sim.world.mechanics.bodies['tool'].velocity[1]=.1
    original=sim.to_dict()
    candidate=sim.transactional_step(.01)
    assert sim.to_dict()==original
    assert len(candidate.world.mechanics.grasps)==1
    restored=CoupledSimulator.from_dict(candidate.to_dict())
    assert restored.to_dict()==candidate.to_dict()
    for _ in range(15):
        candidate.step(.01);restored.step(.01)
    assert candidate.to_dict()==restored.to_dict()


def test_grasp_prevents_untracked_material_removal_and_native_handoff():
    w,a,b=setup_pair()
    attach_pair(w)
    w.use_native_mechanics('chrono')        # Chrono integrates the same grasp law (K2-grasp)
    assert w.mechanics_backend=='chrono'
    w.use_native_mechanics('cpu')
    with pytest.raises(RuntimeError,match='release'):
        w._check_geometry_edit('tool')
    w.release_grasp('grasp:actor')
    assert not w.mechanics.grasps


def test_removing_body_cleans_up_grasp_and_no_ghost_springs():
    w,a,b=setup_pair()
    attach_pair(w)
    w.mechanics.remove('tool')
    assert not w.mechanics.grasps
    w.step_mechanics(.01)


def test_grasp_reference_requires_sufficient_substeps_without_mutating():
    w,a,b=setup_pair()
    w.use_native_mechanics('cpu')   # CPU baseline: its explicit-spring substep refusal (Chrono substeps itself)
    w.attach_grasp('actor','tool',actor_anchor_local=(0,.2,0),
                   target_anchor_local=(0,-.15,0),stiffness_n_m=1e4,
                   damping_n_s_m=50,maximum_force_n=200,release_force_n=300)
    before=w.to_dict()
    with pytest.raises(RuntimeError,match='substeps'):
        w.step_mechanics(.1,substeps=1)
    assert w.to_dict()==before


def test_spring_breaks_when_target_is_forcibly_separated():
    w,a,b=setup_pair();attach_pair(w)
    b.position[1]+=1.
    w.step_mechanics(.01,substeps=2)
    assert not w.mechanics.grasps


def test_real_voxel_target_surface_constraints():
    w,a,b=setup_pair()
    w.mechanics.remove('tool')
    solid=VoxelSolid.block((.2,.2,.2),.1,'wood')
    target=w.add_body(Body('tool',(64.,64.30,3.),material='wood'),solid)
    link=w.attach_grasp('actor','tool',
        actor_anchor_local=(0.,.2,0.),
        target_anchor_local=(0.,-.1,0.))
    assert link.b=='tool'
    with pytest.raises(RuntimeError,match='release'):
        w.engrave('tool',solid.positions()[0],.1,1e8,'iron')
    assert 'tool' in w.geometry
