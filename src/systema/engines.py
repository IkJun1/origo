"""Pluggable external rigid engines. Optional adapters verified against source
API examples, but MUST be validated on the installed engine version.
CPU fallback in mechanics.py is tested in the current artifact environment.

Exact geometry recreation and dynamic fracture topology require adapter upgrades.
"""
from __future__ import annotations
import importlib.util
import math
import numpy as np
from .mechanics import Mechanics,Body
from .materials import FRICTION_PAIRS, RESTITUTION_PAIRS, contact_coefficients, get_material, own_contact_values
from .native_collision import voxel_collision_boxes
from .native_contacts import create_reporter, decode_contact
from .native_terrain import build_flat_ground_patch, build_terrain_collision_patch

class MissingBackend(RuntimeError):pass


# Chrono 10.0.0 SMC Hertz: material restitution input -> measured rebound (iron ball, any
# stiffness or speed). Chrono's damping overshoots low targets and cannot go below ~0.15.
_SMC_RESTITUTION_INPUT = (0.001, .01, .03, .05, .08, .12, .2, .3, .5, .7, .83, .9, .97, 1.)
_SMC_RESTITUTION_MEASURED = (.1499, .1698, .1928, .2108, .235, .265, .3228, .3957, .5498, .7183, .8363, .9025, .9705, 1.)


def chrono_restitution_input(target):
    """Chrono SMC restitution input that reproduces `target`."""
    # shortcut: targets below 0.15 (e.g. the unsourced 0.12 default) come out as ~0.15 in Chrono;
    # needs a custom SMC damping model (C++ build) to go lower.
    return float(np.interp(target, _SMC_RESTITUTION_MEASURED, _SMC_RESTITUTION_INPUT))


def hertz_substep_s(mass_kg, radius_m, young_pa, poisson, partner_young_pa, partner_poisson, speed_m_s, gravity_m_s2):
    """Largest Chrono SMC step for one body: impact contact time /15 and resting vibration period /10.

    Hertz contact time t = 2.87 (m*^2/(R E*^2 v))^(1/5) matched Chrono to 2 %; the divisors are the
    measured stability/rebound limits (DEV_MEMORY). m* = m/2 covers an equal partner.
    """
    e_star = 1./((1-poisson**2)/young_pa + (1-partner_poisson**2)/partner_young_pa)
    reduced = mass_kg/2
    impact = 2.87*(reduced**2/(radius_m*e_star**2*max(speed_m_s, .1)))**.2
    load = mass_kg*max(gravity_m_s2, 1e-3)
    overlap = (9*load**2/(16*radius_m*e_star**2))**(1/3)
    rest = 2*math.pi*math.sqrt(reduced*overlap/(1.5*load))
    return min(impact/15, rest/10)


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

    def __init__(self,bodies,gravity=None,ground_z=0.,geometry=None,joints=None,terrain=None,ground_material='soil'):
        try:import pychrono as c
        except ImportError as exc:raise MissingBackend('PyChrono needs conda install projectchrono::pychrono -c conda-forge') from exc
        # SMC (Hertz): Coulomb sliding without NSC's cone-relaxation lift; no static friction,
        # so resting bodies sleep (DEV_MEMORY). The step is split by stable_substep_s.
        self.c=c;self.system=c.ChSystemSMC()
        self.system.SetCollisionSystemType(c.ChCollisionSystem.Type_BULLET)
        self.gravity=np.array([0,0,-9.80665]) if gravity is None else np.asarray(gravity,dtype=float)
        self.system.SetGravitationalAcceleration(c.ChVector3d(*self.gravity))
        if hasattr(self.system,'SetSleepingAllowed'):
            self.system.SetSleepingAllowed(True)
        self.terrain=terrain
        self.ground_z=float(ground_z)
        self.map={}
        self._contact_props={}
        self._bounding={}
        bodies=tuple(bodies)
        self.geometry = geometry or {}
        self.terrain_patch=(build_terrain_collision_patch(terrain,bodies) if terrain is not None
                            else build_flat_ground_patch(bodies,ground_z,ground_material))
        self.contact_observations=()
        # shortcut: observations are an end-of-call snapshot; an impact that starts and ends inside one
        # call is not observed. Reporting every substep costs ~7x on a 54-body pile (Python call per
        # contact); turn it on for impulse calibration, or accumulate in C++ when contacts feed sound/wear.
        self.report_every_substep=False
        self.contact_reporting_available=False
        self.max_observations_per_step=10000
        self.compound_box_counts={}
        self.contact_materials={}
        try:
            floor=c.ChBody()
            for column in self.terrain_patch.columns:
                shape=c.ChCollisionShapeBox(self._material(column.material),*column.size)
                frame=c.ChFramed(c.ChVector3d(*column.center),
                                c.ChQuaterniond(1.,0.,0.,0.))
                floor.AddCollisionShape(shape,frame)
            floor.EnableCollision(True)
            floor.SetPos(c.ChVector3d(0.,0.,0.))
        except (AttributeError,TypeError) as exc:
            raise MissingBackend('installed PyChrono lacks static compound ground API') from exc
        floor.SetFixed(True)
        # SMC damping uses both masses even for a fixed body; the default 1 kg ground halved the
        # effective mass of a 1 kg ball and under-damped every ground contact.
        if hasattr(floor,'SetMass'):floor.SetMass(1e15)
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
                        shape = c.ChCollisionShapeBox(self._material(box.material), *box.size)
                        frame = c.ChFramed(c.ChVector3d(*box.center), c.ChQuaterniond(1,0,0,0))
                        cb.AddCollisionShape(shape, frame)
                    cb.EnableCollision(True)
                except AttributeError as exc:
                    raise MissingBackend('installed PyChrono lacks compound collision box API') from exc
                self.compound_box_counts[b.id] = len(boxes)
                stiffest = max({box.material for box in boxes}, key=self._stiffness)
                # Box contacts use Chrono's default curvature radius in the Hertz force.
                self._contact_props[b.id] = (float(b.mass), c.ChCollisionInfo.GetDefaultEffectiveCurvatureRadius()
                                             if hasattr(c, 'ChCollisionInfo') else .1, stiffest)
            else:
                # Make contact creation explicit rather than relying on the
                # ChBodyEasySphere default (which differs among API versions).
                try:
                    cb=c.ChBodyEasySphere(b.radius,b.mass/b.volume,False,True,self._material(b.material))
                except TypeError as exc:
                    raise MissingBackend('installed PyChrono lacks collision-enabled sphere constructor') from exc
                if hasattr(cb, 'EnableCollision'):
                    cb.EnableCollision(True)
                self._contact_props[b.id] = (float(b.mass), float(b.radius), b.material)
            if hasattr(cb,'SetName'):cb.SetName(b.id)
            cb.SetPos(c.ChVector3d(*b.position.tolist()))
            cb.SetPosDt(c.ChVector3d(*b.velocity.tolist()))
            cb.SetFixed(bool(b.static))
            cb.SetRot(c.ChQuaterniond(*b.orientation.tolist()))
            cb.SetAngVelParent(c.ChVector3d(*b.angular_velocity.tolist()))
            if hasattr(cb,'SetSleepMinLinVel'):
                # shortcut: static friction is emulated by sleeping (SMC has none): a body below
                # 1 cm/s and 0.04 rad/s for 0.2 s freezes, so steady sliding slower than 1 cm/s is lost.
                cb.SetSleepMinLinVel(.01);cb.SetSleepTime(.2)
            self.system.Add(cb)
            self.map[b.id]=cb
            self._bounding[b.id]=(float(b.radius),bool(b.static))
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
        self._register_pair_coefficients()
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

    def _material(self, name):
        material=self.contact_materials.get(name)
        if material is None:
            friction,restitution=own_contact_values(name)
            props=get_material(name)
            material=self.c.ChContactMaterialSMC()
            material.SetYoungModulus(float(props.young))
            material.SetPoissonRatio(float(props.poisson))
            material.SetFriction(float(friction))
            material.SetRestitution(chrono_restitution_input(restitution))
            # kn is unused while Hertz stiffness comes from E and nu; it carries the material id to the
            # pair callback, because SWIG material pointers there do not match ours.
            if hasattr(material,'SetKn'):
                material.SetKn(float(len(self.contact_materials)+1))
            self.contact_materials[name]=material
        return material

    def _register_pair_coefficients(self):
        """Apply cited cross-material rows that Chrono's min composition cannot express."""
        self._pair_callback=None
        self._pair_error=None
        names=sorted(self.contact_materials)
        rows={}
        for i,a in enumerate(names):
            for b in names[i+1:]:
                pair=frozenset((a,b))
                if pair in FRICTION_PAIRS or pair in RESTITUTION_PAIRS:
                    k=contact_coefficients(a,b)
                    rows[pair]=(float(k.friction),chrono_restitution_input(k.restitution))
        if not rows:
            return   # an empty Python callback alone doubles SMC cost
        c=self.c
        try:
            container=self.system.GetContactContainer()
            base=c.AddContactCallback
        except AttributeError as exc:
            raise MissingBackend('installed PyChrono cannot apply cited cross-material contact rows') from exc
        tag={int(round(m.GetKn())):name for name,m in self.contact_materials.items()}
        backend=self

        class PairCoefficients(base):
            def OnAddContact(self,info,material):
                # An exception escaping a SWIG director aborts the process; keep it for step().
                try:
                    a=tag.get(int(round(c.CastToChContactMaterialSMC(info.shapeA.GetMaterial()).GetKn())))
                    b=tag.get(int(round(c.CastToChContactMaterialSMC(info.shapeB.GetMaterial()).GetKn())))
                    row=rows.get(frozenset((a,b)))
                    if row is not None:
                        composite=c.CastToChContactMaterialCompositeSMC(material)
                        composite.mu_eff,composite.cr_eff=row
                except BaseException as exc:
                    backend._pair_error=exc

        self._pair_callback=PairCoefficients()   # keep a reference: C++ does not own it
        container.RegisterAddContactCallback(self._pair_callback)

    @staticmethod
    def _stiffness(name):
        props=get_material(name)
        return props.young/(1-props.poisson**2)

    def stable_substep_s(self, dt):
        """Largest SMC substep over bodies that can touch anything within dt."""
        ids=list(self.map)
        if not ids:
            return dt
        pos=np.array([[self.map[k].GetPos().x,self.map[k].GetPos().y,self.map[k].GetPos().z] for k in ids])
        vel=np.array([[self.map[k].GetPosDt().x,self.map[k].GetPosDt().y,self.map[k].GetPosDt().z] for k in ids])
        radius=np.array([self._bounding[k][0] for k in ids])
        speed=np.linalg.norm(vel,axis=1)
        reach=speed*dt+1e-3
        ground=(np.array([self.terrain.height(x,y) for x,y in pos[:,:2]]) if self.terrain is not None
                else np.full(len(ids),self.ground_z))
        near=pos[:,2]-radius-ground<=reach
        gap=np.linalg.norm(pos[:,None]-pos[None],axis=2)-radius[:,None]-radius[None]
        np.fill_diagonal(gap,np.inf)
        near|=(gap<=reach[:,None]+reach[None]).any(axis=1)
        names=[self._contact_props[k][2] for k in ids]+[c.material for c in self.terrain_patch.columns]
        partner=get_material(max(names,key=self._stiffness))
        g=float(np.linalg.norm(self.gravity))
        h=float(dt)
        for i in np.flatnonzero(near):
            if self._bounding[ids[i]][1]:
                continue
            mass,eff_radius,name=self._contact_props[ids[i]]
            props=get_material(name)
            h=min(h,hertz_substep_s(mass,eff_radius,props.young,props.poisson,partner.young,partner.poisson,
                                     float(speed[i]+speed.max()),g))
        return h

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
        # Each caller load acts over the full dt. Chrono accumulators persist across
        # DoStepDynamics, so they are set once per call, not per substep (that Python loop
        # was ~90 % of a 54-body run). Both accumulator API generations are supported.
        loads=loads or {}
        substeps=max(int(substeps),math.ceil(dt/self.stable_substep_s(dt)-1e-9))
        if substeps>1_000_000:
            raise RuntimeError('SMC contact needs more than 1e6 substeps; use smaller dt or coarser debris')
        self.last_substeps=substeps
        h=dt/substeps
        observations=[]
        for key,(force,torque) in loads.items():
            # A sleeping body ignores accumulated loads; wake anything that is pushed.
            if (np.any(force) or np.any(torque)) and hasattr(self.map[key],'SetSleeping'):
                self.map[key].SetSleeping(False)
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
        for step_index in range(substeps):
            self.system.DoStepDynamics(h)
            if self._pair_error is not None:
                raise RuntimeError('Chrono pair-coefficient callback failed') from self._pair_error
            if self.report_every_substep or step_index==substeps-1:
                self._report_contacts(h,step_index,observations)
        for cb in self.map.values():
            if getattr(cb,'IsSleeping',lambda:False)():
                # Chrono keeps the last velocity of a frozen body; it is at rest.
                cb.SetPosDt(self.c.ChVector3d(0.,0.,0.));cb.SetAngVelParent(self.c.ChVector3d(0.,0.,0.))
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
