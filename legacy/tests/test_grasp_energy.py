"""Explicit positive grasp dissipation and unresolved release energy owners."""
import numpy as np
import pytest
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.connections.coupling import CoupledSimulator
from systema.connections.stage_diagnostics import capture_stage_metrics


def pair(damping=15.):
    w=World(20)
    w.mechanics.gravity[:]=0.
    w.mechanics.ground_z=-100.
    a=w.add_body(Body('a',(64,64,4),mass=10.,radius=.2))
    b=w.add_body(Body('b',(64,64.4,4),mass=2.,radius=.15))
    w.attach_grasp('a','b',
        actor_anchor_local=(0,.2,0),target_anchor_local=(0,-.15,0),
        stiffness_n_m=100.,damping_n_s_m=damping,
        maximum_force_n=300.,release_force_n=500.,
        release_gap_m=.3,initial_gap_m=.1)
    b.velocity[1]=.25
    return w


def mechanical_plus_dissipation(w):
    m=w.mechanics
    return m.kinetic_energy()+m.grasp_potential_energy()+m.grasp_damping_heat_j


def test_passive_grasp_mechanical_energy_goes_to_damping_reservoir():
    w=pair()
    start=mechanical_plus_dissipation(w)
    for i in range(400):
        w.step_mechanics(.00025,substeps=2)
    m=w.mechanics
    assert m.grasp_damping_heat_j>0
    assert m.grasp_potential_energy()>=0
    assert len(m.grasps)==1
    end=mechanical_plus_dissipation(w)
    assert abs(end-start)/start<.015
    assert capture_stage_metrics(CoupledSimulator(w))['grasp_damping_reservoir_j']>0


def test_zero_damping_does_not_invent_heat():
    w=pair(damping=0.)
    for i in range(100): w.step_mechanics(.00025,substeps=2)
    assert w.mechanics.grasp_damping_heat_j==0.


def test_grasp_release_does_not_silently_lose_elastic_stored_joules():
    w=pair()
    spring=w.mechanics.grasp_potential_energy()
    assert spring>0
    link=w.release_grasp('grasp:a')
    assert link.id=='grasp:a'
    assert not w.mechanics.grasps
    assert w.mechanics.grasp_unresolved_release_energy_j==pytest.approx(spring)
    assert 'grasp_unresolved_release_j' in capture_stage_metrics(CoupledSimulator(w))


def test_automatic_constraint_break_accounts_remaining_spring_energy():
    w=pair()
    w.mechanics.bodies['b'].position[1]+=.3
    w.mechanics.bodies['b'].velocity[:]=0.  # isolate release energy, not extra ballistic work
    at_break=w.mechanics.grasp_potential_energy()
    w.step_mechanics(.001,substeps=2)
    assert not w.mechanics.grasps
    assert w.mechanics.grasp_unresolved_release_energy_j==pytest.approx(at_break)


def test_energy_ledger_is_identical_after_serialized_restart():
    w=pair()
    w.use_native_mechanics('cpu')  # CPU baseline: exact checkpoint replay (Chrono restarts within K2-rereg/K3-fea limits)
    w.step_mechanics(.01,substeps=4)
    sim=CoupledSimulator(w)
    data=sim.to_dict()
    twin=CoupledSimulator.from_dict(data)
    assert twin.to_dict()==data
    assert twin.world.mechanics.grasp_damping_heat_j==pytest.approx(
        w.mechanics.grasp_damping_heat_j)
    for _ in range(25):
        sim.step(.001,mechanics_substeps=4)
        twin.step(.001,mechanics_substeps=4)
    assert sim.to_dict()==twin.to_dict()


def test_energy_reservoir_rejects_invalid_saved_data():
    w=pair()
    data=w.mechanics.to_dict()
    data['grasp_damping_heat_j']=-1
    from systema.k_mechanics.mechanics import Mechanics
    with pytest.raises(ValueError,match='energy'):
        Mechanics.from_dict(data)
