import numpy as np
import pytest
from systema.k_mechanics.mechanics import Body,Mechanics,DistanceJoint
from systema.vec import v3
from systema.units import G

def test_freefall_matches_analytic_small_dt():
    w=Mechanics(ground_z=-1000)
    b=w.add(Body('rock',v3(0,0,10),v3(),.1,1.))
    for _ in range(1000):w.step(.001)
    assert b.position[2]==pytest.approx(10-.5*G,abs=.008)
    assert b.velocity[2]==pytest.approx(-G,abs=1e-4)

def test_resting_ground_and_no_tunnel_short_step():
    w=Mechanics();b=w.add(Body('a',v3(0,0,1),v3(),.2,2.))
    for _ in range(500):w.step(.005)
    assert b.position[2]>=.2-1e-8
    assert abs(b.velocity[2])<.1

def test_pair_impulse_conserves_linear_momentum_frictionless():
    w=Mechanics(gravity=v3(),ground_z=-1e3)
    a=w.add(Body('a',v3(0,0,0),v3(1,0,0),.4,2))
    b=w.add(Body('b',v3(.79,0,0),v3(-1,0,0),.4,3))
    before=w.momentum().copy()
    w.step(.001)
    assert np.allclose(w.momentum(),before,atol=1e-8)

def test_joint_moves_toward_target():
    w=Mechanics(gravity=v3(),ground_z=-100)
    a=w.add(Body('a',v3(0,0,2),v3(),.1,1,static=True))
    b=w.add(Body('b',v3(3,0,2),v3(),.1,1))
    w.joint(DistanceJoint('a','b',1,15,5))
    for _ in range(500):w.step(.005)
    assert abs(np.linalg.norm(b.position-a.position)-1)<.05


def test_external_force_persists_for_all_substeps_and_is_consumed_after_step():
    w=Mechanics(gravity=v3(),ground_z=-100)
    b=w.add(Body('loaded',v3(0,0,2),v3(),.5,2.))
    b.force+=v3(10,0,0)
    w.step(.2,substeps=10)
    assert b.velocity[0]==pytest.approx(1.,abs=1e-12)
    assert b.position[0]==pytest.approx(.11,abs=1e-12)
    assert np.allclose(b.force,v3())
    w.step(.2,substeps=10)
    assert b.velocity[0]==pytest.approx(1.,abs=1e-12)

def test_external_torque_persists_for_all_substeps():
    w=Mechanics(gravity=v3(),ground_z=-100)
    b=w.add(Body('rotor',v3(0,0,2),v3(),.5,1.))
    b.torque+=v3(0,0,2)
    w.step(.1,substeps=10)
    assert b.angular_velocity[2]==pytest.approx(2.,abs=1e-12)
    assert np.allclose(b.torque,v3())

@pytest.mark.parametrize('substeps',[0,-2,1.5,True])
def test_invalid_substeps_rejected(substeps):
    with pytest.raises(ValueError,match='substeps'):
        Mechanics().step(.1,substeps=substeps)


def test_static_body_discards_accumulated_torque():
    w=Mechanics(gravity=v3(),ground_z=-100)
    b=w.add(Body('fixed',v3(0,0,2),static=True))
    b.torque+=v3(2,3,4)
    w.step(.1,substeps=5)
    assert np.allclose(b.torque,v3())
    assert np.allclose(b.angular_velocity,v3())
