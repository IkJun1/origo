"""Native compliant World DistanceJoint -> Chrono ChLinkTSDA fake binding tests."""
import sys
import numpy as np
import pytest
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body,DistanceJoint
from systema.k_mechanics.engines import MissingBackend
from systema.vec import v3
from test_chrono_world_contract import fake_chrono, SystemStub


class FakeTSDA:
    def Initialize(self,a,b,relative,p_a,p_b):
        self.a=a;self.b=b;self.relative=relative;self.p_a=p_a;self.p_b=p_b
    def SetRestLength(self,length):self.rest=length
    def SetSpringCoefficient(self,k):self.k=k
    def SetDampingCoefficient(self,r):self.r=r


class LinkSystem(SystemStub):
    def __init__(self):
        super().__init__();self.links=[]
    def AddLink(self,link):self.links.append(link)


def make_world(monkeypatch):
    api=fake_chrono();api.ChSystemSMC=LinkSystem;api.ChLinkTSDA=FakeTSDA
    monkeypatch.setitem(sys.modules,'pychrono',api)
    w=World(mechanics='cpu');w.mechanics.gravity=v3()
    w.add_body(Body('a',v3(3,3,3),mass=2))
    w.add_body(Body('b',v3(4.5,3,3),mass=3))
    return w


def test_native_chrono_registers_compliant_distance_joint_with_correct_coefficients(monkeypatch):
    w=make_world(monkeypatch)
    w.mechanics.joint(DistanceJoint('a','b',length=1.,stiffness=200.,damping=15.))
    w.use_native_mechanics('chrono')
    backend=w._native_runtime.backend
    assert backend.supports_joints
    assert len(backend.links)==1 and len(backend.system.links)==1
    j=backend.links[0]
    assert j.a is backend.map['a'] and j.b is backend.map['b']
    assert j.relative is False
    assert j.rest==1. and j.k==200. and j.r==15.
    w.step_mechanics(.01)
    assert w._native_runtime.step_count==1


def test_changing_or_removing_joint_rebuilds_native_state(monkeypatch):
    w=make_world(monkeypatch)
    w.use_native_mechanics('chrono')
    assert len(w._native_runtime.backend.links)==0
    j=DistanceJoint('a','b',length=1.,stiffness=40.,damping=8.)
    w.mechanics.joint(j)
    w.step_mechanics(.01)
    assert w._native_runtime.rebuild_count==2
    assert w._native_runtime.backend.links[0].k==40
    j.stiffness=60.
    w.step_mechanics(.01)
    assert w._native_runtime.rebuild_count==3
    assert w._native_runtime.backend.links[0].k==60
    w.mechanics.joints.clear()
    w.step_mechanics(.01)
    assert w._native_runtime.rebuild_count==4
    assert w._native_runtime.backend.links==[]


def test_missing_native_joint_api_fails_closed(monkeypatch):
    w=make_world(monkeypatch)
    w.mechanics.joint(DistanceJoint('a','b',length=1.))
    api=sys.modules['pychrono'];del api.ChLinkTSDA
    with pytest.raises(MissingBackend,match='ChLinkTSDA'):
        w.use_native_mechanics('chrono')
    assert w.mechanics_backend=='cpu'


def test_native_joint_no_rigid_length_claim(monkeypatch):
    w=make_world(monkeypatch)
    w.mechanics.joint(DistanceJoint('a','b',length=1.,stiffness=80.,damping=10.))
    w.use_native_mechanics('chrono')
    assert np.linalg.norm(w.mechanics.bodies['b'].position-w.mechanics.bodies['a'].position)==pytest.approx(1.5)
    # As in the CPU reference, DistanceJoint is compliant; it does NOT instantly project to 1m.
