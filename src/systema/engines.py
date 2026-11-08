"""Pluggable external rigid engines. Optional adapters verified against source
API examples, but MUST be validated on the installed engine version.
CPU fallback in mechanics.py is tested in the current artifact environment.

Exact geometry recreation and dynamic fracture topology require adapter upgrades.
"""
from __future__ import annotations
import importlib.util
import numpy as np
from .mechanics import Mechanics,Body
from .materials import get_material
from .native_collision import voxel_collision_boxes
from .native_contacts import create_reporter, decode_contact
from .native_terrain import build_terrain_collision_patch

class MissingBackend(RuntimeError):pass

def backend_status():
    return {'cpu_reference':True,
            'project_chrono_available':importlib.util.find_spec('pychrono') is not None,
            'newton_available':importlib.util.find_spec('newton') is not None,
            'cantera_available':importlib.util.find_spec('cantera') is not None}

class ChronoCompoundBodies:
    """Optional PyChrono rigid bodies: spheres and material-aware voxel-box unions.

    World and Chrono never integrate the same body. Compound collision boxes
    retain exact occupied voxels, but they are not arbitrary triangle meshes.
    Real-world contact observations and compliant distance links require
    native API revalidation on an installed Chrono workstation.
    """
    supports_voxels = True  # native compound boxes, exact voxel occupancy; NO general triangle mesh
    supports_terrain = True  # finite static box-column approximation, not exact surface mesh
    supports_joints = True  # World DistanceJoint is a compliant spring-damper, not a rigid constraint
    max_voxel_boxes = 4096

    def __init__(self,bodies,gravity=None,ground_z=0.,geometry=None,joints=None,terrain=None):
        try:import pychrono as c
        except ImportError as exc:raise MissingBackend('PyChrono needs conda install projectchrono::pychrono -c conda-forge') from exc
        self.c=c;self.system=c.ChSystemNSC()
        self.system.SetCollisionSystemType(c.ChCollisionSystem.Type_BULLET)
        self.system.SetGravitationalAcceleration(c.ChVector3d(*(np.array([0,0,-9.80665]) if gravity is None else gravity)))
        self.mat=c.ChContactMaterialNSC()
        self.mat.SetFriction(.6)
        self.map={}
        bodies=tuple(bodies)
        self.geometry = geometry or {}
        self.terrain_patch=(build_terrain_collision_patch(terrain,bodies)
                            if terrain is not None else None)
        self.contact_observations=()
        self.contact_reporting_available=False
        self.max_observations_per_step=10000
        self.compound_box_counts={}
        self.contact_materials={}
        if self.terrain_patch is None:
            # Explicit collision=True: some Chrono versions default easy bodies
            # to visual-only geometry.
            try:
                floor=c.ChBodyEasyBox(8192,8192,1,2000,False,True,self.mat)
            except TypeError as exc:
                raise MissingBackend('installed PyChrono lacks collision-enabled box constructor') from exc
            if hasattr(floor, 'EnableCollision'):
                floor.EnableCollision(True)
            floor.SetPos(c.ChVector3d(4096,4096,ground_z-.5))
        else:
            try:
                floor=c.ChBody()
                for column in self.terrain_patch.columns:
                    material=self.contact_materials.get(column.material)
                    if material is None:
                        material=c.ChContactMaterialNSC()
                        material.SetFriction(float(get_material(column.material).friction))
                        self.contact_materials[column.material]=material
                    shape=c.ChCollisionShapeBox(material,*column.size)
                    frame=c.ChFramed(c.ChVector3d(*column.center),
                                    c.ChQuaterniond(1.,0.,0.,0.))
                    floor.AddCollisionShape(shape,frame)
                floor.EnableCollision(True)
                floor.SetPos(c.ChVector3d(0.,0.,0.))
            except (AttributeError,TypeError) as exc:
                raise MissingBackend('installed PyChrono lacks static compound terrain API') from exc
        floor.SetFixed(True)
        if hasattr(floor,'SetName'):floor.SetName('__systema_ground__')
        self.ground=floor
        self.system.Add(floor)
        for b in bodies:
            if b.id=='__systema_ground__':
                raise ValueError('reserved native ground identifier')
            if b.id in self.geometry:
                solid = self.geometry[b.id]
                boxes = voxel_collision_boxes(solid, max_boxes=self.max_voxel_boxes)
                # No fallback to a spherical proxy on invalid/missing PyChrono APIs.
                try:
                    cb = c.ChBody()
                    cb.SetMass(float(b.mass))
                    inertia = b.inertia_local
                    if inertia is None:
                        raise ValueError('voxel body requires shape-derived inertia tensor')
                    cb.SetInertiaXX(c.ChVector3d(*np.diag(inertia).tolist()))
                    cb.SetInertiaXY(c.ChVector3d(float(inertia[0,1]),float(inertia[0,2]),float(inertia[1,2])))
                    for box in boxes:
                        if box.material not in self.contact_materials:
                            material = c.ChContactMaterialNSC()
                            material.SetFriction(float(get_material(box.material).friction))
                            self.contact_materials[box.material] = material
                        shape = c.ChCollisionShapeBox(self.contact_materials[box.material], *box.size)
                        frame = c.ChFramed(c.ChVector3d(*box.center), c.ChQuaterniond(1,0,0,0))
                        cb.AddCollisionShape(shape, frame)
                    cb.EnableCollision(True)
                except AttributeError as exc:
                    raise MissingBackend('installed PyChrono lacks compound collision box API') from exc
                self.compound_box_counts[b.id] = len(boxes)
            else:
                # Make contact creation explicit rather than relying on the
                # ChBodyEasySphere default (which differs among API versions).
                try:
                    cb=c.ChBodyEasySphere(b.radius,b.mass/b.volume,False,True,self.mat)
                except TypeError as exc:
                    raise MissingBackend('installed PyChrono lacks collision-enabled sphere constructor') from exc
                if hasattr(cb, 'EnableCollision'):
                    cb.EnableCollision(True)
            if hasattr(cb,'SetName'):cb.SetName(b.id)
            cb.SetPos(c.ChVector3d(*b.position.tolist()))
            cb.SetPosDt(c.ChVector3d(*b.velocity.tolist()))
            cb.SetFixed(bool(b.static))
            cb.SetRot(c.ChQuaterniond(*b.orientation.tolist()))
            cb.SetAngVelParent(c.ChVector3d(*b.angular_velocity.tolist()))
            self.system.Add(cb)
            self.map[b.id]=cb
        self.links=[]
        for joint in joints or ():
            if joint.a not in self.map or joint.b not in self.map:
                raise ValueError('native distance joint endpoints are not registered')
            try:
                link=c.ChLinkTSDA()
                a=self.map[joint.a];b=self.map[joint.b]
                link.Initialize(a,b,False,a.GetPos(),b.GetPos())
                link.SetRestLength(float(joint.length))
                link.SetSpringCoefficient(float(joint.stiffness))
                link.SetDampingCoefficient(float(joint.damping))
                if hasattr(self.system,'AddLink'):
                    self.system.AddLink(link)
                else:
                    self.system.Add(link)
                self.links.append(link)
            except (AttributeError,TypeError) as exc:
                raise MissingBackend('installed PyChrono lacks compatible ChLinkTSDA distance spring API') from exc
        self.accumulators={}
        for key,cb in self.map.items():
            self.accumulators[key]=cb.AddAccumulator() if hasattr(cb,'AddAccumulator') else None
        try:
            container=self.system.GetContactContainer()
        except AttributeError:
            container=None
        self.contact_container=container
        self._reporter=create_reporter(c, lambda *values: None) if container is not None else None
        self.contact_reporting_available=(self._reporter is not None
                                          and callable(getattr(container,'ReportAllContacts',None)))

    def _contact_body_id(self, contactable):
        if contactable is None:
            raise RuntimeError('null Chrono contactable cannot be identified')
        # In SWIG the same native pointer may be wrapped in a fresh proxy.
        candidate=contactable
        # PyChrono exposes different downcast names across releases. SWIG
        # contactable proxies may not themselves expose ChBody.GetName().
        for cast_name in ('CastToChBody', 'CastContactableToChBody'):
            caster=getattr(self.c,cast_name,None)
            if not callable(caster):
                continue
            try:
                casted=caster(contactable)
            except (TypeError, ValueError):
                continue  # Try the next API before rejecting the contact.
            if casted is not None:
                candidate=casted
                break
        if candidate is None:
            raise RuntimeError('Chrono contactable is not a rigid body')
        for key, body in self.map.items():
            if candidate is body or candidate == body:
                return key
        if candidate is self.ground or candidate == self.ground:
            return None
        get_name=(getattr(candidate,'GetName',None) or
                  getattr(candidate,'GetNameString',None))
        if not callable(get_name):
            raise RuntimeError('Chrono contactable cannot be mapped to World id; check PyChrono ChBody cast API')
        name=str(get_name())
        if name=='__systema_ground__':return None
        if name not in self.map:
            raise RuntimeError('unknown Chrono contact body: '+name)
        return name

    def _report_contacts(self, substep_dt, substep_index, buffer):
        if not self.contact_reporting_available:
            return
        def collect(*values):
            if len(buffer)>=self.max_observations_per_step:
                raise RuntimeError('Chrono contact observation count exceeds configured limit')
            buffer.append(decode_contact(values,self._contact_body_id,substep_dt,substep_index))
        reporter=create_reporter(self.c,collect)
        if reporter is None:
            raise RuntimeError('Chrono contact reporting vanished during step')
        before=len(buffer)
        self.contact_container.ReportAllContacts(reporter)
        # Never let a collector error escape through a C++ SWIG director:
        # the wrapper converts it to a process abort instead of a traceback.
        if reporter.callback_error is not None:
            raise reporter.callback_error
        if hasattr(self.contact_container,'GetNumContacts') and self.contact_container.GetNumContacts()>0 and before==len(buffer):
            raise RuntimeError('Chrono reports contacts, but callback returned none')

    def step(self,dt,loads=None,substeps=1):
        # Apply each caller load across the full dt, clearing native accumulators
        # before every substep. Chrono API changed in the accumulator rewrite;
        # both signatures are supported, but real versions require PC smoke tests.
        loads=loads or {}
        h=dt/substeps
        observations=[]
        for step_index in range(substeps):
            for key,cb in self.map.items():
                force,torque=loads.get(key,(np.zeros(3),np.zeros(3)))
                idx=self.accumulators[key]
                if idx is None:
                    cb.EmptyAccumulators()
                    cb.AccumulateForce(self.c.ChVector3d(*force), cb.GetPos(), False)
                    cb.AccumulateTorque(self.c.ChVector3d(*torque), False)
                else:
                    cb.EmptyAccumulator(idx)
                    cb.AccumulateForce(idx, self.c.ChVector3d(*force), cb.GetPos(), False)
                    cb.AccumulateTorque(idx, self.c.ChVector3d(*torque), False)
            self.system.DoStepDynamics(h)
            self._report_contacts(h,step_index,observations)
        self.contact_observations=tuple(observations)

    def states(self):
        out={}
        for key,cb in self.map.items():
            p,v,q,w=cb.GetPos(),cb.GetPosDt(),cb.GetRot(),cb.GetAngVelParent()
            out[key]=dict(position=np.array([p.x,p.y,p.z]),
                          velocity=np.array([v.x,v.y,v.z]),
                          orientation=np.array([q.e0,q.e1,q.e2,q.e3]),
                          angular_velocity=np.array([w.x,w.y,w.z]))
        return out

ChronoSpheres = ChronoCompoundBodies  # legacy compatibility alias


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
