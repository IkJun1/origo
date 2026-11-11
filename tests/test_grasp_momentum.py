"""Central spring-dashpot force must not create angular momentum."""
import numpy as np
import pytest
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.connections.coupling import CoupledSimulator
from systema.connections.stage_diagnostics import capture_stage_metrics


def setup(damping=45.):
    w=World(19)
    w.mechanics.gravity[:]=0
    w.mechanics.ground_z=-100
    a=w.add_body(Body('actor',(64.,64.,4.),radius=.2,mass=10.))
    b=w.add_body(Body('tool',(64.,64.38,4.),radius=.15,mass=2.))
    w.attach_grasp('actor','tool',actor_anchor_local=(0,.2,0),
                   target_anchor_local=(0,-.15,0),
                   stiffness_n_m=100.,damping_n_s_m=damping,
                   maximum_force_n=300.,release_force_n=500.)
    b.velocity[0]=.4
    return w,a,b


def test_force_pair_is_central_even_with_relative_transverse_velocity():
    w,a,b=setup()
    original_l=w.mechanics.angular_momentum().copy()
    original_p=w.mechanics.momentum().copy()
    w.mechanics.grasp_force(w.mechanics.grasps[0],dt_s=.001)
    a_contact=a.position+np.array([0.,.2,0.])
    b_contact=b.position+np.array([0.,-.15,0.])
    moment=(np.cross(a.position,a.force)+a.torque+
            np.cross(b.position,b.force)+b.torque)
    assert np.linalg.norm(moment)<1e-9
    assert np.allclose(a.force,-b.force,atol=1e-12)
    assert np.linalg.norm(np.cross(b_contact-a_contact,a.force))<1e-12
    assert w.mechanics.angular_momentum()==pytest.approx(original_l)
    assert w.mechanics.momentum()==pytest.approx(original_p)


def test_long_run_linear_and_angular_momentum_are_conserved():
    w,a,b=setup()
    original_l=w.mechanics.angular_momentum().copy()
    original_p=w.mechanics.momentum().copy()
    for _ in range(160):w.step_mechanics(.001,substeps=4)
    assert np.allclose(w.mechanics.angular_momentum(),original_l,rtol=0,atol=5e-7)
    assert np.allclose(w.mechanics.momentum(),original_p,rtol=0,atol=1e-8)
    assert len(w.mechanics.grasps)==1


def test_zero_damping_passive_spring_stores_finite_energy():
    w,a,b=setup(damping=0.)
    b.velocity[:]=[0.,.2,0.]
    initial=w.mechanics.kinetic_energy()+w.mechanics.grasp_potential_energy()
    for _ in range(240):w.step_mechanics(.0005,substeps=4)
    final=w.mechanics.kinetic_energy()+w.mechanics.grasp_potential_energy()
    assert initial>0
    assert abs(final/initial-1.)<.015


def test_grasp_energy_metric_is_snapshot_stable():
    w,a,b=setup()
    sim=CoupledSimulator(w)
    assert capture_stage_metrics(sim)['grasp_elastic_energy_j']>0
    data=sim.to_dict()
    twin=CoupledSimulator.from_dict(data)
    assert twin.to_dict()==data
    assert twin.world.mechanics.grasp_potential_energy()==pytest.approx(
        sim.world.mechanics.grasp_potential_energy())


def test_bad_angular_momentum_origin_does_not_modify_world():
    w,a,b=setup()
    snap=w.to_dict()
    with pytest.raises(ValueError):
        w.mechanics.angular_momentum((float('nan'),0,0))
    assert w.to_dict()==snap
