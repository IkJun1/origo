"""PyChrono binding contract using a fake Python API, NOT engine validation."""
import sys
import types
import numpy as np
import pytest
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.vec import v3


class Vec:
    def __init__(self,x,y,z):self.x=x;self.y=y;self.z=z

class Quaternion:
    def __init__(self,*q):self.e0,self.e1,self.e2,self.e3=q

class BodyStub:
    def __init__(self,*args):
        self.p=Vec(0,0,0);self.v=Vec(0,0,0);self.w=Vec(0,0,0)
        self.q=Quaternion(1,0,0,0);self.fixed=False
        self.mass = 1.
        self.force=Vec(0,0,0);self.torque=Vec(0,0,0)
        self.shapes=[];self.collision_enabled=False;self.inertiaXX=None;self.inertiaXY=None
    def SetMass(self,m):self.mass=m
    def SetInertiaXX(self,v):self.inertiaXX=[v.x,v.y,v.z]
    def SetInertiaXY(self,v):self.inertiaXY=[v.x,v.y,v.z]
    def AddCollisionShape(self,shape,frame):self.shapes.append((shape,frame))
    def EnableCollision(self,state):self.collision_enabled=state
    def SetPos(self,v):self.p=v
    def SetPosDt(self,v):self.v=v
    def SetRot(self,q):self.q=q
    def SetAngVelParent(self,v):self.w=v
    def SetFixed(self,v):self.fixed=v
    def GetPos(self):return self.p
    def GetPosDt(self):return self.v
    def GetRot(self):return self.q
    def GetAngVelParent(self):return self.w
    def AddAccumulator(self):return 0
    def EmptyAccumulator(self,idx):
        assert idx==0
        self.force=Vec(0,0,0);self.torque=Vec(0,0,0)
    def AccumulateForce(self,idx,force,point,is_local):
        assert idx==0 and not is_local
        self.force=force
    def AccumulateTorque(self,idx,torque,is_local):
        assert idx==0 and not is_local
        self.torque=torque

class SystemStub:
    def __init__(self):self.parts=[];self.gravity=v3();self.container=ContainerStub()
    def GetContactContainer(self):return self.container
    def SetCollisionSystemType(self,*a):pass
    def SetGravitationalAcceleration(self,g):self.gravity=v3(g.x,g.y,g.z)
    def Add(self,b):self.parts.append(b)
    def DoStepDynamics(self,dt):
        for b in self.parts:
            if b.fixed:continue
            b.v=Vec(b.v.x+dt*b.force.x+dt*self.gravity[0],
                    b.v.y+dt*b.force.y+dt*self.gravity[1],
                    b.v.z+dt*b.force.z+dt*self.gravity[2])
            b.p=Vec(b.p.x+dt*b.v.x,b.p.y+dt*b.v.y,b.p.z+dt*b.v.z)
            b.w=Vec(b.w.x+dt*b.torque.x,b.w.y+dt*b.torque.y,b.w.z+dt*b.torque.z)

class MatStub:
    def SetFriction(self,x):self.friction=x
    def SetRestitution(self,x):self.restitution=x
    def SetYoungModulus(self,x):self.young=x
    def SetPoissonRatio(self,x):self.poisson=x
    def SetKn(self,x):self.kn=x
    def GetKn(self):return self.kn

class ContainerStub:
    def __init__(self):self.add_callbacks=[]
    def RegisterAddContactCallback(self,cb):self.add_callbacks.append(cb)

class ShapeBoxStub:
    def __init__(self,material,*size):self.material=material;self.size=size

class FrameStub:
    def __init__(self,position,rotation):self.position=position;self.rotation=rotation


def fake_chrono():
    return types.SimpleNamespace(ChSystemSMC=SystemStub,
        ChCollisionSystem=types.SimpleNamespace(Type_BULLET=1),
        ChVector3d=Vec,ChQuaterniond=Quaternion,
        ChContactMaterialSMC=MatStub,
        ChBodyEasyBox=BodyStub,ChBodyEasySphere=BodyStub,ChBody=BodyStub,
        ChCollisionShapeBox=ShapeBoxStub,ChFramed=FrameStub,
        AddContactCallback=type('AddContactCallback',(object,),{}))


def test_chrono_authoritative_world_path_uses_native_api_and_no_double_gravity(monkeypatch):
    monkeypatch.setitem(sys.modules,'pychrono',fake_chrono())
    w=World();w.mechanics.gravity=v3(0,0,-3)
    b=w.add_body(Body('ball',v3(3,3,3),v3(),.2,2.,angular_velocity=v3(0,0,.7)))
    w.use_native_mechanics('chrono')
    b.force[:]=v3(5,0,0)
    w.advance(.1,physics_step=.1)
    assert b.position[2]==pytest.approx(3-.03)
    # Fake backend uses unit mass, so the point is to verify that the native
    # result is authoritative and not integrated a second time by CPU.
    assert b.velocity[0]==pytest.approx(.5)
    assert b.angular_velocity[2]==pytest.approx(.7)
    assert np.allclose(b.force,v3())
    assert w._native_runtime.rebuild_count==1
    w.add_body(Body('other',[6,3,3],material='wood'))
    w.advance(.1,physics_step=.1)
    assert set(w._native_runtime.backend.map)=={'ball','other'}


def test_chrono_state_rebuild_after_radius_change(monkeypatch):
    monkeypatch.setitem(sys.modules,'pychrono',fake_chrono())
    w=World();w.mechanics.gravity=v3()
    b=w.add_body(Body('ball',v3(3,3,3),v3(),.2,2.))
    w.use_native_mechanics()
    w.step_mechanics(.01)
    assert w._native_runtime.rebuild_count==1
    b.radius=.4
    w.step_mechanics(.01)
    assert w._native_runtime.rebuild_count==2
    assert w._native_runtime.backend.map['ball'] is not None
