"""Pluggable external rigid engines. Optional adapters verified against source
API examples, but MUST be validated on the installed engine version.
CPU fallback in mechanics.py is tested in the current artifact environment.

Exact geometry recreation and dynamic fracture topology require adapter upgrades.
"""
from __future__ import annotations
import importlib.util
import math
from types import SimpleNamespace
import numpy as np
from systema.k_mechanics.mechanics import Mechanics,Body
from systema.m_matter.materials import FRICTION_PAIRS, RESTITUTION_PAIRS, contact_coefficients, get_material, own_contact_values
from systema.k_mechanics.native_collision import voxel_collision_boxes
from systema.k_mechanics.native_contacts import create_reporter, decode_contact
from systema.k_mechanics.native_terrain import (build_flat_ground_patch, build_terrain_mesh_patch, dynamic_surface_heights,
                             surface_moved)

class MissingBackend(RuntimeError):pass


def deformable_bounds(solid, origin):
    """Bounding sphere of a deformable's current nodes, shaped like a Body for patch builders."""
    pos=np.asarray(origin,dtype=float)+solid.node_position_local_m
    centre=(pos.max(axis=0)+pos.min(axis=0))/2
    return SimpleNamespace(id=None,position=centre,velocity=np.zeros(3),
                           radius=max(float(np.linalg.norm(pos-centre,axis=1).max()),1e-6))


def c_default_radius(chrono):
    info=getattr(chrono,'ChCollisionInfo',None)
    return float(info.GetDefaultEffectiveCurvatureRadius()) if info is not None else .1


# Chrono 10.0.0 SMC Hertz: material restitution input -> measured rebound (iron ball, any
# stiffness or speed). Chrono's damping overshoots low targets and cannot go below ~0.15.
_SMC_RESTITUTION_INPUT = (0.001, .01, .03, .05, .08, .12, .2, .3, .5, .7, .83, .9, .97, 1.)
_SMC_RESTITUTION_MEASURED = (.1499, .1698, .1928, .2108, .235, .265, .3228, .3957, .5498, .7183, .8363, .9025, .9705, 1.)


def chrono_restitution_input(target):
    """Chrono SMC restitution input that reproduces `target`."""
    # shortcut: targets below 0.15 (e.g. the unsourced 0.12 default) come out as ~0.15 in Chrono;
    # needs a custom SMC damping model (C++ build) to go lower.
    return float(np.interp(target, _SMC_RESTITUTION_MEASURED, _SMC_RESTITUTION_INPUT))


def ground_footprint(bodies, deformables=None):
    """Moving owners the ground patch must cover: non-fixed bodies and deformable bounds."""
    return (tuple(b for b in bodies if not b.static)+
            tuple(deformable_bounds(solid,origin) for solid,origin,_ in (deformables or {}).values()))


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
    supports_deformables = True  # Chrono FEA corotational tets with automatic contact; World keeps the state
    supports_grasps = True  # CPU GraspConstraint law on zero-length ChLinkTSDA (K2-grasp)
    max_voxel_boxes = 4096

    def __init__(self,bodies,gravity=None,ground_z=0.,geometry=None,joints=None,terrain=None,ground_material='soil',
                 deformables=None,grasps=None):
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
        self._tags={}
        self.deformables={}
        deformables=dict(deformables or {})
        bodies=tuple(bodies)
        self.geometry = geometry or {}
        # Only moving owners need ground (a fixed body never touches it), and the ground patch size
        # sets the per-substep collision cost (~3.5 ms per substep for 1.1e5 terrain triangles).
        footprint=ground_footprint(bodies,deformables)
        self.ground_material=ground_material
        # An empty (or all-fixed) scene has no ground to size; a new moving body rebuilds the engine.
        self.terrain_patch=self._ground_patch(footprint)
        self.contact_observations=()
        # shortcut: observations are an end-of-call snapshot; an impact that starts and ends inside one
        # call is not observed. Reporting every substep costs ~7x on a 54-body pile (Python call per
        # contact); turn it on for impulse calibration, or accumulate in C++ when contacts feed sound/wear.
        self.report_every_substep=False
        self.contact_reporting_available=False
        self.max_observations_per_step=10000
        self.compound_box_counts={}
        self.contact_materials={}
        self.ground=self._make_floor(self.terrain_patch)
        self.system.Add(self.ground)
        self.terrain_updates=0
        self.ground_moves=0
        self._sleep_resume_s=None
        self._surface=[a.copy() for a in dynamic_surface_heights(terrain)] if terrain is not None else []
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
        if deformables:
            self._add_deformables(deformables)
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
        self.grasps={}
        for grasp in grasps or ():
            self._add_grasp(grasp)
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
        # Per-pair impulse sums over each call (K2-rec). Contract stubs have no native system pointer.
        self.contact_records=None
        if hasattr(self.system,'this'):
            from systema.k_mechanics.chrono_accumulator import ContactAccumulator
            self.contact_records=ContactAccumulator(self.system)
        self.contact_sums=()
        self.sleeping=frozenset()

    def _add_grasp(self, grasp):
        """CPU GraspConstraint law on a zero-rest-length ChLinkTSDA (NUMERICS K2-grasp)."""
        c=self.c
        if grasp.a not in self.map or grasp.b not in self.map:
            raise ValueError('native grasp endpoints are not registered')
        law=_GraspLaw(c, grasp)
        link=c.ChLinkTSDA()
        link.Initialize(self.map[grasp.a],self.map[grasp.b],True,
                        c.ChVector3d(*grasp.anchor_a_local),c.ChVector3d(*grasp.anchor_b_local))
        link.SetRestLength(0.)
        link.RegisterForceFunctor(law)
        self.system.AddLink(link)
        for key in (grasp.a,grasp.b):
            # A sleeping body ignores the spring, so a held object would hang frozen in the air.
            self.map[key].SetSleeping(False)
            self.map[key].SetSleepingAllowed(False)
        self.grasps[grasp.id]=(link,law)

    def _make_floor(self, patch):
        c=self.c
        try:
            floor=c.ChBody()
            for column in getattr(patch,'columns',()):
                shape=c.ChCollisionShapeBox(self._material(column.material),*column.size)
                frame=c.ChFramed(c.ChVector3d(*column.center),
                                c.ChQuaterniond(1.,0.,0.,0.))
                floor.AddCollisionShape(shape,frame)
            if hasattr(patch,'triangles'):
                from systema.k_mechanics.chrono_accumulator import fill_mesh
                materials=np.asarray(patch.triangle_materials)
                for name in patch.materials:      # one static mesh per contact material
                    mesh=fill_mesh(c.ChTriangleMeshConnected(),patch.vertices,patch.triangles[materials==name])
                    floor.AddCollisionShape(c.ChCollisionShapeTriangleMesh(self._material(name),mesh,True,False,0.),
                                            c.ChFramed())
            floor.EnableCollision(patch is not None)
            floor.SetPos(c.ChVector3d(0.,0.,0.))
        except (AttributeError,TypeError) as exc:
            raise MissingBackend('installed PyChrono lacks static compound ground API') from exc
        floor.SetFixed(True)
        # SMC damping uses both masses even for a fixed body; the default 1 kg ground halved the
        # effective mass of a 1 kg ball and under-damped every ground contact.
        if hasattr(floor,'SetMass'):floor.SetMass(1e15)
        if hasattr(floor,'SetName'):floor.SetName('__systema_ground__')
        return floor

    def _ground_patch(self, footprint):
        if not footprint:
            return None
        if self.terrain is not None:
            return build_terrain_mesh_patch(self.terrain,footprint)
        return build_flat_ground_patch(footprint,self.ground_z,self.ground_material)

    def _swap_ground(self, patch):
        floor=self._make_floor(patch)
        self.system.RemoveBody(self.ground)
        self.ground=floor
        self.system.Add(floor)
        self.system.GetCollisionSystem().BindItem(floor)   # items added after initialization are not bound
        self.terrain_patch=patch

    def move_ground(self, footprint):
        """Re-centre the ground patch on moving bodies near its edge without rebuilding the engine.

        The surface is unchanged where old and new patches overlap, so bodies keep their sleep state.
        """
        self._swap_ground(self._ground_patch(footprint))
        self.ground_moves+=1

    def refresh_terrain(self, terrain, footprint, tolerance_m=1e-3):
        """Swap only the ground when sediment/snow moved the surface by more than tolerance_m.

        Bodies and links stay. Every body is woken and kept from sleeping for one sleep time:
        Chrono keeps the old sleep start time, so a merely woken body falls asleep again at once
        and the rising ground would bury it.
        shortcut: the surface jumps by up to tolerance_m at a swap (energy enters through the new
        overlap) and all bodies wake; swap per region and ramp the surface if that matters.
        """
        surface=dynamic_surface_heights(terrain)
        if not footprint:                 # an empty scene has no ground to keep in step
            self._surface=[a.copy() for a in surface]
            return False
        if not surface_moved(self._surface,surface,tolerance_m):
            return False
        self._swap_ground(build_terrain_mesh_patch(terrain,footprint))
        for cb in self.map.values():
            if hasattr(cb,'SetSleepingAllowed'):
                cb.SetSleeping(False)
                cb.SetSleepingAllowed(False)
        self._sleep_resume_s=self.system.GetChTime()+.2
        self._surface=[a.copy() for a in surface]
        self.terrain_updates+=1
        return True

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
            self._tag(material,name)
            self.contact_materials[name]=material
        return material

    def _tag(self,material,name):
        if hasattr(material,'SetKn'):
            material.SetKn(float(len(self._tags)+1))
            self._tags[len(self._tags)+1]=name

    def _add_deformables(self,deformables):
        """Chrono FEA mesh per World deformable: corotational tets, HHT, automatic contact surface."""
        c=self.c
        try:
            import pychrono.fea as fea
            # HHT: implicit Euler damps a 1 m cantilever to 0.10 of its amplitude in 3 periods.
            self.system.SetTimestepperType(c.ChTimestepper.Type_HHT)
            self.system.SetSolver(c.ChSolverSparseLU())
            # HHT's own step control fails to converge at world coordinates (~64 m: 38k Newton
            # iterations, 260 ms per step); we already split the step, so use fixed HHT steps.
            c.CastToChTimestepperHHT(self.system.GetTimestepper()).SetStepControl(False)
        except (ImportError,AttributeError) as exc:
            raise MissingBackend('installed PyChrono lacks the FEA module, HHT or sparse LU') from exc
        for name,(solid,origin,material) in sorted(deformables.items()):
            friction,restitution=own_contact_values(material)
            surface_material=c.ChContactMaterialSMC()
            surface_material.SetYoungModulus(float(solid.young_pa))
            surface_material.SetPoissonRatio(float(solid.poisson))
            surface_material.SetFriction(float(friction))
            surface_material.SetRestitution(chrono_restitution_input(restitution))
            self._tag(surface_material,material)
            continuum=fea.ChContinuumElastic()
            continuum.SetYoungModulus(float(solid.young_pa));continuum.SetPoissonRatio(float(solid.poisson))
            continuum.SetDensity(float(solid.density_kg_m3))
            mesh=fea.ChMesh()
            rest=np.asarray(origin,dtype=float)+solid.mesh.xyz
            # A node's construction point is its undeformed reference (X0); then move it to the state.
            nodes=[fea.ChNodeFEAxyz(c.ChVector3d(*p)) for p in rest]
            seed=solid.native_acceleration_m_s2
            for k,(node,x,u,v) in enumerate(zip(nodes,rest,solid.displacement_m,solid.velocity_m_s)):
                node.SetPos(c.ChVector3d(*(x+u)))
                node.SetPosDt(c.ChVector3d(*v))
                if seed is not None:
                    node.SetPosDt2(c.ChVector3d(*seed[k]))   # HHT restarts exactly from its last state
                mesh.AddNode(node)
            for i in solid.fixed_nodes:
                nodes[int(i)].SetFixed(True)
            for tet,active in zip(solid.mesh.tets,solid.mesh.active):
                if active:
                    element=fea.ChElementTetraCorot_4()
                    element.SetNodes(*(nodes[int(i)] for i in tet))
                    element.SetMaterial(continuum)
                    mesh.AddElement(element)
            contact=fea.ChContactSurfaceMesh(surface_material)
            mesh.AddContactSurface(contact)
            # A thin sphere-swept skin lets Bullet find triangle contacts; it offsets contact by this much.
            contact.AddFacesFromBoundary(mesh,1e-4)
            if hasattr(mesh,'SetName'):
                mesh.SetName('deformable:'+name)   # lets contact reports name the World deformable
            self.system.Add(mesh)
            self.deformables[name]=(nodes,np.asarray(origin,dtype=float),solid,mesh)

    def deformable_states(self):
        """World-frame Chrono node state as (displacement, velocity) relative to each rest mesh."""
        out={}
        for name,(nodes,origin,solid,_) in self.deformables.items():
            pos=np.array([[n.GetPos().x,n.GetPos().y,n.GetPos().z] for n in nodes])
            vel=np.array([[n.GetPosDt().x,n.GetPosDt().y,n.GetPosDt().z] for n in nodes])
            acc=np.array([[n.GetPosDt2().x,n.GetPosDt2().y,n.GetPosDt2().z] for n in nodes])
            out[name]=(pos-origin-solid.mesh.xyz,vel,acc)
        return out

    def _register_pair_coefficients(self):
        """Apply cited cross-material rows that Chrono's min composition cannot express."""
        self._pair_callback=None
        self._pair_error=None
        names=sorted(set(self._tags.values()))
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
        tag=dict(self._tags)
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
        """Largest substep for SMC contact, deformable meshes and explicit grasp springs."""
        h=self._contact_substep_s(dt)
        for _,law in self.grasps.values():
            g=law.grasp
            # Same bound as the CPU grasp check: h*sqrt(k*(1/m_a+1/m_b)) <= 0.4.
            im=sum(0. if self._bounding[k][1] else 1./self._contact_props[k][0] for k in (g.a,g.b))
            if im>0:
                h=min(h,.4/math.sqrt(g.stiffness_n_m*im))
        return h

    def _contact_substep_s(self, dt):
        """Largest SMC substep over bodies (and deformable meshes) that can touch anything within dt."""
        entries=[]   # position, velocity, bounding radius, static, mass, Hertz radius, E, nu
        asleep=[]
        for k,cb in self.map.items():
            asleep.append(bool(getattr(cb,'IsSleeping',lambda:False)()))
            mass,eff_radius,name=self._contact_props[k]
            props=get_material(name)
            entries.append(((cb.GetPos().x,cb.GetPos().y,cb.GetPos().z),(cb.GetPosDt().x,cb.GetPosDt().y,cb.GetPosDt().z),
                            self._bounding[k][0],self._bounding[k][1],mass,eff_radius,props.young,props.poisson))
        for nodes,_,solid,_ in self.deformables.values():
            pos=np.array([[n.GetPos().x,n.GetPos().y,n.GetPos().z] for n in nodes])
            vel=np.array([[n.GetPosDt().x,n.GetPosDt().y,n.GetPosDt().z] for n in nodes])
            centre=(pos.max(axis=0)+pos.min(axis=0))/2
            free=np.setdiff1d(np.arange(len(nodes)),solid.fixed_nodes)
            # A mesh contacts through triangles whose lightest node sets the Hertz contact time.
            entries.append((tuple(centre),tuple(vel[np.argmax(np.linalg.norm(vel,axis=1))]),
                            float(np.linalg.norm(pos-centre,axis=1).max()),not len(free),
                            float(solid.node_mass_kg[free].min()) if len(free) else 1.,
                            c_default_radius(self.c),solid.young_pa,solid.poisson))
            asleep.append(False)
        if not entries:
            return dt
        pos=np.array([e[0] for e in entries]);vel=np.array([e[1] for e in entries])
        radius=np.array([e[2] for e in entries])
        speed=np.linalg.norm(vel,axis=1)
        reach=speed*dt+1e-3
        if self.terrain is not None:
            # Clearance normal to the local slope: on a slope a body touches while its centre is
            # still r/cos(theta) above the ground vertically (the vertical test let 1 ms steps
            # drive a ball into granite).
            ground,gx,gy,ground_material=self.terrain.sample_many(pos[:,0],pos[:,1])
            clearance=(pos[:,2]-ground)/np.sqrt(1.+gx*gx+gy*gy)-radius
        else:
            clearance=pos[:,2]-radius-self.ground_z
            ground_material=np.full(len(entries),self.terrain_patch.materials[0] if self.terrain_patch else '')
        touches_ground=clearance<=reach
        gap=np.linalg.norm(pos[:,None]-pos[None],axis=2)-radius[:,None]-radius[None]
        np.fill_diagonal(gap,np.inf)
        touches=gap<=reach[:,None]+reach[None]
        g=float(np.linalg.norm(self.gravity))
        h=float(dt)
        for _,_,solid,_ in self.deformables.values():
            # shortcut: elastic vibration is resolved with 100 steps per fundamental period, but not
            # below 1e-5 s, so stiff small parts do not resolve their own sub-millisecond ringing
            # (HHT damps it); lower the floor when that vibration matters (e.g. impact sound).
            h=min(h,max(solid.fundamental_period_s/100,1e-5))
        # Each body is sized against the partners it can actually reach: the ground material under it
        # and the bodies within reach. A scene-wide stiffest material made a flint stone on soil
        # substep like flint on flint (2002 substeps per 20 ms in the observer scene).
        awake=~np.asarray(asleep)
        for i,(_,_,_,static,mass,eff_radius,young,poisson) in enumerate(entries):
            # A sleeping body is not integrated; it needs small substeps only once an awake body can
            # reach it within dt and wake it (a resting 1.8 kg flint stone otherwise kept ~18
            # substeps per 20 ms for the whole observer session).
            if static or (asleep[i] and not (touches[i] & awake).any()):
                continue
            partners=[(entries[j][6],entries[j][7],float(speed[i]+speed[j])) for j in np.flatnonzero(touches[i])]
            if touches_ground[i]:
                ground_props=get_material(str(ground_material[i]))
                partners.append((ground_props.young,ground_props.poisson,float(speed[i])))
            for partner_young,partner_poisson,closing in partners:
                h=min(h,hertz_substep_s(mass,eff_radius,young,poisson,partner_young,partner_poisson,closing,g))
        return h

    def _contact_body_id(self, contactable):
        if contactable is None:
            raise RuntimeError('null Chrono contactable cannot be identified')
        item=getattr(contactable,'GetPhysicsItem',lambda:None)()
        name=str(item.GetName()) if item is not None and hasattr(item,'GetName') else ''
        if name.startswith('deformable:'):
            return name.removeprefix('deformable:')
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
        if self._sleep_resume_s is not None and self.system.GetChTime()>=self._sleep_resume_s:
            for cb in self.map.values():
                cb.SetSleepingAllowed(True)
            self._sleep_resume_s=None
        records=self.contact_records
        if records is not None:
            records.clear()
        for step_index in range(substeps):
            self.system.DoStepDynamics(h)
            if self._pair_error is not None:
                raise RuntimeError('Chrono pair-coefficient callback failed') from self._pair_error
            if records is not None:
                records.report(h,step_index)
            if self.report_every_substep or step_index==substeps-1:
                self._report_contacts(h,step_index,observations)
        sleeping=[]
        for key,cb in self.map.items():
            if getattr(cb,'IsSleeping',lambda:False)():
                # Chrono keeps the last velocity of a frozen body; it is at rest.
                cb.SetPosDt(self.c.ChVector3d(0.,0.,0.));cb.SetAngVelParent(self.c.ChVector3d(0.,0.,0.))
                sleeping.append(key)
        # Asleep at the end or at any substep: Chrono did not integrate such a body for the whole call.
        self.sleeping=frozenset(sleeping)|(records.slept() if records is not None else frozenset())
        self.contact_sums=tuple(records.fetch()) if records is not None else ()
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


def _GraspLaw(c, grasp):
    """ForceFunctor with the CPU grasp law: F = k L + c dL/dt, capped, broken past release limits.

    Chrono evaluates the functor once in each step's end Update and integrates the next step with
    that force, so the damper heat of a step is the power at an evaluation times the time to the
    next one; the last power stays pending for the next call. A broken grasp pulls with zero force
    and the World removes it after the call.
    shortcut: Chrono's TSDA direction is undefined at exactly zero length (the CPU law falls back to
    damping the relative velocity there); add that branch if anchors can coincide exactly.
    """
    class Law(c.ForceFunctor):
        def __init__(self):
            super().__init__()
            self.grasp=grasp
            self.heat_j=0.
            self.broken_length_m=None
            self._time=None
            self._power=0.

        def evaluate(self, time, rest_length, length, velocity, link):
            g=self.grasp
            if self._time is not None and time>self._time:
                self.heat_j+=self._power*(time-self._time)
            self._time=time
            if self.broken_length_m is not None:
                self._power=0.
                return 0.
            force=g.stiffness_n_m*length+g.damping_n_s_m*velocity
            power=g.damping_n_s_m*velocity*velocity
            if length>g.release_gap_m or abs(force)>g.release_force_n:
                self.broken_length_m=float(length)
                self._power=0.
                return 0.
            if abs(force)>g.maximum_force_n:
                scale=g.maximum_force_n/abs(force)
                force*=scale
                power*=scale
            self._power=power
            return -force          # negative pulls the anchors together
    return Law()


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
