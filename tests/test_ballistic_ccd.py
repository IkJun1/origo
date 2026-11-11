"""Analytic pair and flat-ground sphere time of impact prevent tunneling."""
# CPU baseline file: CPU-only ballistic CCD; Chrono counterparts are the tests/test_k0*_chrono_*.py files.
import copy
import numpy as np
import pytest
from systema.k_mechanics.mechanics import Mechanics,Body
from systema.k_mechanics.continuous_collisions import sphere_pair_toi,flat_ground_toi
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.connections.transaction import TransactionFailure


def moving_pair():
    m=Mechanics(gravity=(0.,0.,0.),ground_z=-100.)
    m.add(Body('projectile',(64.,64.,2.),velocity=(100.,0.,0.),radius=.1,mass=1.))
    m.add(Body('target',(65.,64.,2.),radius=.1,mass=10.,static=True))
    return m


def test_analytic_sphere_time_of_impact_is_correct_for_fast_pair():
    m=moving_pair()
    assert sphere_pair_toi(*list(m.bodies.values()),m.gravity,.02)==pytest.approx(.008)
    events=m.step_ballistic_ccd(.02)
    assert len(events)>=1
    assert any(e.b=='target' for e in events)
    projectile=m.bodies['projectile']
    assert projectile.position[0]<65.
    assert projectile.velocity[0]<0.


def test_discrete_sphere_solver_tunnels_through_thin_obstacle():
    m=moving_pair()
    m.step(.02)
    assert len(m.last_contacts)==0
    assert m.bodies['projectile'].position[0]>65.


def test_gravity_ground_sweep_detects_time_before_below_floor():
    m=Mechanics(gravity=(0,0,-9.80665),ground_z=0.)
    b=m.add(Body('fast',(64,64,2),velocity=(0,0,-100),radius=.1))
    t=flat_ground_toi(b,m.gravity[2],m.ground_z,.03)
    assert 0<t<.03
    events=m.step_ballistic_ccd(.03)
    assert len(events)>=1
    assert b.position[2]>=.1-1e-9
    assert b.velocity[2]>0


def test_two_freely_falling_spheres_have_analytic_relative_collision():
    m=Mechanics(gravity=(0.,0.,-9.80665),ground_z=-100.)
    a=m.add(Body('a',(64,64,8),velocity=(20,0,0),radius=.2))
    b=m.add(Body('b',(65,64,8),velocity=(0,0,0),radius=.2))
    t=sphere_pair_toi(a,b,m.gravity,.1)
    assert t==pytest.approx(.03)
    p_before=m.momentum().copy()
    m.step_ballistic_ccd(.05)
    after=m.momentum()
    assert np.allclose(after[:2],p_before[:2],atol=1e-12)


def test_unsupported_voxel_joints_or_external_force_fail_without_mutation():
    m=moving_pair()
    m.bodies['projectile'].force[0]=1.
    before=copy.deepcopy(m.to_dict())
    with pytest.raises(RuntimeError,match='external force'):
        m.step_ballistic_ccd(.02)
    assert m.to_dict()==before
    m.bodies['projectile'].force[0]=0.
    m.terrain_sampler=lambda x,y: None
    with pytest.raises(RuntimeError,match='flat-ground'):
        m.step_ballistic_ccd(.02)


def test_world_candidate_step_keeps_old_state_and_selects_swept_events():
    w=World(mechanics='cpu')
    w.mechanics.ground_z=-100.
    w.mechanics.gravity[:]=0.
    w.add_body(Body('projectile',(64,64,2),velocity=(100,0,0),radius=.1))
    w.add_body(Body('target',(65,64,2),radius=.1,static=True))
    sim=CoupledSimulator(w)
    before=sim.to_dict()
    proposed=sim.transactional_step(.02,ballistic_ccd=True)
    assert sim.to_dict()==before
    assert proposed.world.time==pytest.approx(.02)
    assert proposed.diagnostics.mechanics_contacts>=1
    assert proposed.world.mechanics.bodies['projectile'].velocity[0]<0.


def test_overlapping_start_rejected_without_committing_any_bodies():
    m=Mechanics(gravity=(0,0,0),ground_z=-100)
    m.add(Body('a',(64,64,2),radius=.5))
    m.add(Body('b',(64.2,64,2),radius=.5))
    before=copy.deepcopy(m.to_dict())
    with pytest.raises(ValueError,match='overlapping'):m.step_ballistic_ccd(.01)
    assert m.to_dict()==before
