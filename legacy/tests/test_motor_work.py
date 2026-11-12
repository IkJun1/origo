"""External mechanical work is explicit, not confused with spring or gravity."""
import numpy as np
import pytest
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.connections.coupling import CoupledSimulator
from systema.connections.stage_diagnostics import capture_stage_metrics


def make():
    w=World(14)
    w.mechanics.ground_z=-100.
    w.mechanics.gravity[:]=0.
    a=w.add_body(Body('actor',(64.,64.,4.),mass=10.,radius=.2))
    b=w.add_body(Body('object',(64.,64.38,4.),mass=2.,radius=.15))
    w.attach_grasp('actor','object',actor_anchor_local=(0,.2,0),
                   target_anchor_local=(0,-.15,0),
                   stiffness_n_m=100.,damping_n_s_m=15.,
                   maximum_force_n=500.,release_force_n=800.)
    b.velocity[1]=.2
    return w


def mechanical_total(m):
    return (m.kinetic_energy()+m.grasp_potential_energy()
            +m.grasp_damping_heat_j)


def test_two_body_motor_work_agrees_with_increment_of_kinetic_elastic_and_heat():
    w=make()
    m=w.mechanics
    before=mechanical_total(m)
    for step in range(500):
        w.mechanics.bodies['actor'].force[:]=[0,25.,0.]
        w.step_mechanics(.0002,substeps=2)
    gained=mechanical_total(m)-before
    assert m.external_load_work_j>0
    assert m.gravity_work_j==0.
    assert abs(gained-m.external_load_work_j)/m.external_load_work_j<.02


def test_no_force_world_does_not_generate_fictitious_motor_work():
    w=make()
    for step in range(100):w.step_mechanics(.001,substeps=2)
    assert w.mechanics.external_load_work_j==0.


def test_gravity_work_is_recorded_separately_from_operator_motor_work():
    w=World(19)
    w.mechanics.ground_z=-100.
    a=w.add_body(Body('falling',(64,64,5.),radius=.1,mass=1.))
    w.step_mechanics(.01)
    assert w.mechanics.external_load_work_j==0.
    assert w.mechanics.gravity_work_j>0.
    assert w.mechanics.kinetic_energy()>0


def test_motor_work_journal_remains_exact_on_restart_and_rollbacks():
    w=make()
    sim=CoupledSimulator(w)
    sim.world.mechanics.bodies['actor'].force[:]=[0,25.,0.]
    original=sim.to_dict()
    candidate=sim.transactional_step(.001,mechanics_substeps=4)
    assert sim.to_dict()==original
    assert candidate.world.mechanics.external_load_work_j>0
    saved=candidate.to_dict()
    twin=CoupledSimulator.from_dict(saved)
    assert twin.to_dict()==saved
    assert 'external_load_work_j' in capture_stage_metrics(twin)


@pytest.mark.parametrize('field',('external_load_work_j','gravity_work_j'))
def test_nonfinite_saved_work_rejected(field):
    from systema.k_mechanics.mechanics import Mechanics
    data=make().mechanics.to_dict()
    data[field]=float('nan')
    with pytest.raises(ValueError,match='work'):
        Mechanics.from_dict(data)
