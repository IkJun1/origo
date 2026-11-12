"""Impulse-only kinetic losses are distinct from numerical energy creation."""
import numpy as np
import pytest
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body,Mechanics
from systema.connections.coupling import CoupledSimulator
from systema.connections.stage_diagnostics import capture_stage_metrics


def world_for_ground():
    w=World(14)
    w.mechanics.ground_z=0
    w.mechanics.gravity[:]=0
    b=w.add_body(Body('fall',(64.,64.,.105),radius=.1,mass=2.,
                      velocity=(0.,0.,-3.)))
    return w,b


def test_single_ground_impact_kinetic_energy_loss_is_accounted():
    w,b=world_for_ground()
    before=w.mechanics.kinetic_energy()
    w.step_mechanics(.01)
    m=w.mechanics
    assert m.contact_dissipation_j>0
    assert m.contact_numerical_gain_j==0
    assert len(m.last_contacts)==1 and m.last_contacts[0].impulse>0
    assert m.kinetic_energy()+m.contact_dissipation_j==pytest.approx(
        before,abs=1e-10)
    assert capture_stage_metrics(CoupledSimulator(w))['contact_dissipation_j']>0


def test_two_sphere_impulses_conserve_linear_momentum_and_track_energy():
    w=World(15)
    w.mechanics.gravity[:]=0
    w.mechanics.ground_z=-100
    w.add_body(Body('a',(64,64,3),velocity=(10,0,0),mass=1.,radius=.1))
    w.add_body(Body('b',(64.25,64,3),mass=1.,radius=.1))
    before_p=w.mechanics.momentum().copy()
    before_e=w.mechanics.kinetic_energy()
    w.step_mechanics(.01)
    m=w.mechanics
    assert m.contact_dissipation_j>0
    assert np.allclose(m.momentum(),before_p,atol=1e-10)
    assert m.kinetic_energy()+m.contact_dissipation_j-m.contact_numerical_gain_j==pytest.approx(
        before_e,abs=1e-10)


def test_free_flight_accumulates_no_fictitious_collision_heat():
    w=World(6);w.mechanics.gravity[:]=0;w.mechanics.ground_z=-100
    w.add_body(Body('a',(64,64,3),radius=.1))
    w.add_body(Body('b',(64.8,64,3),radius=.1))
    for _ in range(10):w.step_mechanics(.01)
    assert w.mechanics.contact_dissipation_j==0
    assert w.mechanics.contact_numerical_gain_j==0


def test_collision_energy_owner_survives_full_snapshot():
    w,b=world_for_ground()
    w.step_mechanics(.01)
    s=CoupledSimulator(w)
    copied=CoupledSimulator.from_dict(s.to_dict())
    assert copied.to_dict()==s.to_dict()
    assert copied.world.mechanics.contact_dissipation_j==pytest.approx(
        s.world.mechanics.contact_dissipation_j)


def test_invalid_contact_energy_owner_rejected():
    w,b=world_for_ground()
    snap=w.mechanics.to_dict()
    snap['contact_dissipation_j']=-1.
    with pytest.raises(ValueError,match='contact kinetic'):
        Mechanics.from_dict(snap)
