"""Pluggable external rigid engines. Optional adapters verified against source
API examples, but MUST be validated on the installed engine version.
CPU fallback in mechanics.py is tested in the current artifact environment.

Exact geometry recreation and dynamic fracture topology require adapter upgrades.
"""
from __future__ import annotations
import importlib.util
import numpy as np
from .mechanics import Mechanics,Body

class MissingBackend(RuntimeError):pass

def backend_status():
    return {'cpu_reference':True,
            'project_chrono_available':importlib.util.find_spec('pychrono') is not None,
            'newton_available':importlib.util.find_spec('newton') is not None,
            'cantera_available':importlib.util.find_spec('cantera') is not None}

class ChronoSpheres:
    """Optional PyChrono 10 sphere experiment. Builds own engine-owned contacts.
    Rebuild if body topology changes. World and Chrono must not integrate the
    same body in one step. Uses latest official ChBodyEasySphere API.
    """
    def __init__(self,bodies):
        try:import pychrono as c
        except ImportError as exc:raise MissingBackend('PyChrono needs conda install projectchrono::pychrono -c conda-forge') from exc
        self.c=c;self.system=c.ChSystemNSC()
        self.system.SetCollisionSystemType(c.ChCollisionSystem.Type_BULLET)
        self.system.SetGravitationalAcceleration(c.ChVector3d(0,0,-9.80665))
        self.mat=c.ChContactMaterialNSC()
        self.mat.SetFriction(.6)
        self.map={}
        floor=c.ChBodyEasyBox(300,300,1,2000,self.mat)
        floor.SetFixed(True)
        floor.SetPos(c.ChVector3d(0,0,-.5))
        self.system.Add(floor)
        for b in bodies:
            cb=c.ChBodyEasySphere(b.radius,b.mass/b.volume,self.mat)
            cb.SetPos(c.ChVector3d(*b.position.tolist()))
            cb.SetPosDt(c.ChVector3d(*b.velocity.tolist()))
            cb.SetFixed(bool(b.static))
            self.system.Add(cb);self.map[b.id]=cb
    def step(self,dt):self.system.DoStepDynamics(dt)
    def states(self):
        out={}
        for key,cb in self.map.items():
            p=cb.GetPos();v=cb.GetPosDt()
            out[key]=dict(position=np.array([p.x,p.y,p.z]),velocity=np.array([v.x,v.y,v.z]))
        return out

class NewtonSpheres:
    """Optional Newton Physics 1.7+ XPBD sphere experiment.
    CPU fallback may be slow. Dynamic topology requires model rebuild.
    """
    def __init__(self,bodies):
        try:import newton,warp as wp
        except ImportError as exc:raise MissingBackend('pip install newton') from exc
        self.wp=wp;self.newton=newton;self.identifiers=[]
        builder=newton.ModelBuilder();builder.add_ground_plane()
        for b in bodies:
            body=builder.add_body(xform=wp.transform(tuple(b.position.tolist()),wp.quat_identity()),mass=b.mass,label=b.id)
            builder.add_shape_sphere(body,radius=b.radius)
            self.identifiers.append(b.id)
        self.model=builder.finalize()
        self.solver=newton.solvers.SolverXPBD(self.model)
        self.s0=self.model.state();self.s1=self.model.state();self.control=self.model.control()
        self.pipeline=newton.CollisionPipeline(self.model)
        self.contacts=self.pipeline.contacts()
        newton.eval_fk(self.model,self.model.joint_q,self.model.joint_qd,self.s0)
    def step(self,dt):
        self.s0.clear_forces()
        self.pipeline.collide(self.s0,self.contacts)
        self.solver.step(self.s0,self.s1,self.control,self.contacts,dt)
        self.s0,self.s1=self.s1,self.s0
    def states(self):
        p=self.s0.body_q.numpy()
        v=self.s0.body_qd.numpy()
        return {id:dict(position=p[i,:3].copy(),velocity=v[i,:3].copy()) for i,id in enumerate(self.identifiers)}
