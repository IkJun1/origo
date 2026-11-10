"""CPU rigid-body reference solver: sphere/voxel contacts, tensor inertia,
plane contact, restitution, Coulomb friction, compliant distance joints.
Not an engineering-grade universal convex/concave collision solver.
"""
from __future__ import annotations
from dataclasses import dataclass,field
import math
import numpy as np
from .vec import v3,normalized,serial
from .materials import contact_coefficients, get_material
from .units import G,positive
from .voxel_contacts import rotation_matrix, ground_contact, terrain_ground_contact, voxel_sphere_contact, voxel_voxel_contact

@dataclass
class Body:
    id:str
    position:np.ndarray=field(default_factory=v3)
    velocity:np.ndarray=field(default_factory=v3)
    radius:float=.1
    mass:float=1.
    material:str='granite'
    static:bool=False
    angular_velocity:np.ndarray=field(default_factory=v3)
    orientation:np.ndarray=field(default_factory=lambda: np.array([1.,0.,0.,0.])) # quaternion wxyz
    force:np.ndarray=field(default_factory=v3)
    torque:np.ndarray=field(default_factory=v3)
    charge:float=0.
    temperature:float=293.15
    geometry_revision:int=0
    inertia_local:np.ndarray|None=None # exact local-frame voxel inertia; None means solid sphere
    def __post_init__(self):
        self.position=np.array(self.position,dtype=float)
        self.velocity=np.array(self.velocity,dtype=float)
        self.angular_velocity=np.array(self.angular_velocity,dtype=float)
        self.orientation=np.array(self.orientation,dtype=float)
        norm=float(np.linalg.norm(self.orientation))
        if self.orientation.shape!=(4,) or not np.isfinite(norm) or norm<=1e-12:
            raise ValueError('orientation must be a finite nonzero quaternion')
        # Preserve an already unit quaternion exactly on snapshot reload;
        # unconditional re-normalization changed valid bits and broke replay.
        if abs(norm-1.)>1e-12:
            self.orientation/=norm
        self.force=np.array(self.force,dtype=float)
        self.torque=np.array(self.torque,dtype=float)
        # Reject corrupt external/snapshot state before it enters integration.
        for name in ('position','velocity','angular_velocity','force','torque'):
            value=getattr(self,name)
            if value.shape!=(3,) or not np.isfinite(value).all():
                raise ValueError(f'{name} must be a finite XYZ vector')
        for name in ('charge','temperature'):
            value=getattr(self,name)
            if isinstance(value,(bool,np.bool_)) or not isinstance(value,(int,float,np.number)) or not math.isfinite(float(value)):
                raise ValueError(f'{name} must be finite')
        if self.temperature<=0:
            raise ValueError('temperature must be above absolute zero')
        if self.inertia_local is not None:
            self.inertia_local=np.array(self.inertia_local,dtype=float)
            if (self.inertia_local.shape!=(3,3) or not np.isfinite(self.inertia_local).all()
                or not np.allclose(self.inertia_local,self.inertia_local.T,atol=1e-12)
                or np.linalg.eigvalsh(self.inertia_local).min()<=0):
                raise ValueError('local inertia must be a symmetric positive-definite 3x3 tensor')
        positive(self.radius,'radius');positive(self.mass,'mass');get_material(self.material)
    @property
    def inv_mass(self):return 0. if self.static else 1./self.mass
    @property
    def volume(self):return 4./3.*np.pi*self.radius**3
    @property
    def inv_inertia(self):
        if self.static:return 0.
        if self.inertia_local is None:return 2.5/(self.mass*self.radius*self.radius)
        return float(np.trace(np.linalg.inv(self.inertia_local))/3) # legacy isotropic approximation
    @property
    def inertia_world(self):
        local=(np.eye(3)*(2./5.*self.mass*self.radius*self.radius)
               if self.inertia_local is None else self.inertia_local)
        rot=rotation_matrix(self.orientation)
        return rot @ local @ rot.T
    @property
    def inv_inertia_world(self):
        return np.zeros((3,3)) if self.static else np.linalg.inv(self.inertia_world)
    def apply_force_at_point(self,force,point):
        force=np.asarray(force,dtype=float);point=np.asarray(point,dtype=float)
        self.force+=force
        self.torque+=np.cross(point-self.position,force)
    def as_dict(self):
        return dict(id=self.id,position=serial(self.position),velocity=serial(self.velocity),
            radius=self.radius,mass=self.mass,material=self.material,static=self.static,
            angular_velocity=serial(self.angular_velocity),orientation=serial(self.orientation),force=serial(self.force),torque=serial(self.torque),
            charge=self.charge,temperature=self.temperature,geometry_revision=self.geometry_revision,
            inertia_local=None if self.inertia_local is None else self.inertia_local.tolist())
    @classmethod
    def from_dict(cls,d):return cls(**d)

@dataclass
class DistanceJoint:
    a:str
    b:str
    length:float
    stiffness:float=1000.
    damping:float=30.

@dataclass
class GraspConstraint:
    """Finite-force, equal-and-opposite body-to-body anchor spring.

    NOT a rigid weld or anatomical hand. Both contact anchors are expressed
    in local coordinates of their respective bodies. Strain is allowed and
    maximum spring force or extension can cause a deterministic release.
    """
    id:str
    a:str
    b:str
    anchor_a_local:tuple[float,float,float]
    anchor_b_local:tuple[float,float,float]
    stiffness_n_m:float=600.
    damping_n_s_m:float=45.
    maximum_force_n:float=1200.
    release_force_n:float=1800.
    release_gap_m:float=.30

    def __post_init__(self):
        if not isinstance(self.id,str) or not self.id or not isinstance(self.a,str) or not self.a or not isinstance(self.b,str) or not self.b or self.a==self.b:
            raise ValueError('grasp must link distinct named bodies')
        for key in ('anchor_a_local','anchor_b_local'):
            arr=np.asarray(getattr(self,key),dtype=float)
            if arr.shape!=(3,) or not np.isfinite(arr).all():
                raise ValueError('grasp anchors must be finite XYZ coordinates')
            setattr(self,key,tuple(map(float,arr)))
        for key in ('stiffness_n_m','damping_n_s_m','maximum_force_n',
                    'release_force_n','release_gap_m'):
            v=float(getattr(self,key))
            if not math.isfinite(v) or v<0 or (key!='damping_n_s_m' and v==0):
                raise ValueError('grasp limits must be positive; damping may be zero')
            setattr(self,key,v)
        if self.release_force_n<self.maximum_force_n:
            raise ValueError('break force must not be below permitted force cap')

    def to_dict(self):
        return dict(id=self.id,a=self.a,b=self.b,
                    anchor_a_local=list(self.anchor_a_local),
                    anchor_b_local=list(self.anchor_b_local),
                    stiffness_n_m=self.stiffness_n_m,
                    damping_n_s_m=self.damping_n_s_m,
                    maximum_force_n=self.maximum_force_n,
                    release_force_n=self.release_force_n,
                    release_gap_m=self.release_gap_m)

    @classmethod
    def from_dict(cls,data):
        return cls(**data)


@dataclass
class Contact:
    a:str
    b:str|None
    impulse:float
    point:np.ndarray
    normal:np.ndarray
    relative_speed:float
    material_a:str|None=None
    material_b:str|None=None
    dissipated_energy_j:float=0.
    heat_processed:bool=False
    impulse_on_a:np.ndarray|None=None  # world-frame N*s, including tangential friction
    duration_s:float|None=None
    substep_index:int|None=None
    point_a_local:np.ndarray|None=None
    point_b_local:np.ndarray|None=None
    geometry_revision_a:int|None=None
    geometry_revision_b:int|None=None

class Mechanics:
    def __init__(self,gravity=None,ground_z=0.,ground_material='soil'):
        self.gravity=np.array(v3(0,0,-G) if gravity is None else gravity,dtype=float)
        self.ground_z=ground_z
        self.ground_material=ground_material
        self.bodies:dict[str,Body]={}
        self.joints:list[DistanceJoint]=[]
        self.grasps:list[GraspConstraint]=[]
        self.grasp_damping_heat_j=0.0
        self.grasp_thermalized_j=0.0
        # Ephemeral per-mechanics-step observed damper Joules, never a new source.
        self.last_grasp_damping_j={}
        self.grasp_damping_processed=False
        self.grasp_unresolved_release_energy_j=0.0
        # Explicit numerical work of LOADS entering the CPU integrator,
        # separately from internal joint/gripper forces.
        self.external_load_work_j=0.0
        self.gravity_work_j=0.0
        self.contact_dissipation_j=0.0
        self.contact_numerical_gain_j=0.0
        self.contact_thermalized_j=0.0
        self.last_contacts:list[Contact]=[]
        self.voxel_shapes={} # registered by World; never serialized twice
        self.terrain_sampler=None  # runtime-only global terrain callback, World owns config
    def add(self,b:Body):
        if b.id in self.bodies:raise ValueError('duplicate body id')
        self.bodies[b.id]=b
        return b
    def remove(self,body_id):
        """Remove body and all constraints referencing it, avoiding dangling joints."""
        for g in self.grasps:
            if g.a==body_id or g.b==body_id:
                self.grasp_unresolved_release_energy_j+=self._grasp_elastic_energy(g)
        b=self.bodies.pop(body_id)
        self.voxel_shapes.pop(body_id,None)
        self.joints=[j for j in self.joints if j.a!=body_id and j.b!=body_id]
        self.grasps=[j for j in self.grasps if j.a!=body_id and j.b!=body_id]
        return b
    def register_voxel(self,body_id,solid):
        if body_id not in self.bodies:raise KeyError(body_id)
        if not solid.occupied:raise ValueError('cannot register empty collision solid')
        self.voxel_shapes[body_id]=solid
    def joint(self,j:DistanceJoint):
        if j.a not in self.bodies or j.b not in self.bodies:raise ValueError('unknown joint body')
        self.joints.append(j)
    def add_grasp(self,j:GraspConstraint):
        if not isinstance(j,GraspConstraint):
            raise TypeError('expected GraspConstraint')
        if j.a not in self.bodies or j.b not in self.bodies:
            raise ValueError('grasp bodies must exist')
        if self.bodies[j.a].static and self.bodies[j.b].static:
            raise ValueError('cannot grasp two static bodies')
        if any(x.id==j.id for x in self.grasps):
            raise ValueError('duplicate grasp identifier')
        if any(x.a==j.a for x in self.grasps):
            raise ValueError('actor already has a grasp')
        self.grasps.append(j)
        return j

    def _grasp_elastic_energy(self,g):
        a=self.bodies[g.a]
        b=self.bodies[g.b]
        pa=a.position+rotation_matrix(a.orientation)@g.anchor_a_local
        pb=b.position+rotation_matrix(b.orientation)@g.anchor_b_local
        return .5*g.stiffness_n_m*float(np.dot(pb-pa,pb-pa))

    def release_grasp(self,grasp_id):
        for k,item in enumerate(self.grasps):
            if item.id==grasp_id:
                # The reference does not invent an external spring-release
                # energy destination (sound/heat/actuator); record its
                # unresolved amount for conservation accounting.
                self.grasp_unresolved_release_energy_j+=self._grasp_elastic_energy(item)
                return self.grasps.pop(k)
        raise KeyError('unknown grasp ID')

    def _predict_grasp_force(self,j):
        """Pure SI force prediction reused by integrator and tactile sensor."""
        a=self.bodies[j.a];b=self.bodies[j.b]
        ra=rotation_matrix(a.orientation)@j.anchor_a_local
        rb=rotation_matrix(b.orientation)@j.anchor_b_local
        separation=(b.position+rb)-(a.position+ra)
        length=float(np.linalg.norm(separation))
        relative=(b.velocity+np.cross(b.angular_velocity,rb)
                  -a.velocity-np.cross(a.angular_velocity,ra))
        if length>1e-12:
            normal=separation/length
            radial=float(relative@normal)
            force=(j.stiffness_n_m*length+
                   j.damping_n_s_m*radial)*normal
            damping_power=j.damping_n_s_m*radial*radial
        else:
            force=j.damping_n_s_m*relative
            damping_power=j.damping_n_s_m*float(relative@relative)
        magnitude=float(np.linalg.norm(force))
        if not np.isfinite(magnitude) or not np.isfinite(length):
            raise FloatingPointError('nonfinite grasp constraint force')
        breaks=length>j.release_gap_m or magnitude>j.release_force_n
        if magnitude>j.maximum_force_n:
            scale=j.maximum_force_n/magnitude
            force=force*scale
            damping_power*=scale
        return a,b,ra,rb,force,breaks,damping_power

    def grasp_load_n(self,actor_id):
        """Host-only scalar gripper load for body-local tactile perception.

        This is a spring-law predicted load, not a force sensor calibrated
        against hardware. No target object identity is disclosed.
        """
        total=0.
        for grasp in self.grasps:
            if grasp.a!=actor_id:
                continue
            a,b,ra,rb,force,breaks,_=self._predict_grasp_force(grasp)
            total+=float(np.linalg.norm(force))
        return total

    def grasp_force(self,j,*,dt_s):
        """Apply a central, equal-and-opposite internal force and its torques."""
        if not np.isfinite(dt_s) or dt_s<=0:
            raise ValueError('grasp integration duration must be finite and positive')
        a,b,ra,rb,proposed,breaks,damping_power=self._predict_grasp_force(j)
        if breaks:
            return True
        q=damping_power*dt_s
        if not math.isfinite(q) or q<0:
            raise FloatingPointError('nonfinite grasp damping work')
        self.grasp_damping_heat_j+=q
        self.last_grasp_damping_j[j.id]=self.last_grasp_damping_j.get(j.id,0.)+q
        if not a.static:
            a.force+=proposed
            a.torque+=np.cross(ra,proposed)
        if not b.static:
            b.force-=proposed
            b.torque-=np.cross(rb,proposed)
        return False

    def kinetic_energy(self):
        return sum(.5*b.mass*np.dot(b.velocity,b.velocity)
                   +.5*b.angular_velocity @ b.inertia_world @ b.angular_velocity
                   for b in self.bodies.values() if not b.static)
    def momentum(self):return sum((b.mass*b.velocity for b in self.bodies.values() if not b.static),start=v3())

    @staticmethod
    def _contact_kinetic(b):
        if b is None or b.static:
            return 0.
        return float(.5*b.mass*(b.velocity@b.velocity)+
                     .5*b.angular_velocity@b.inertia_world@b.angular_velocity)

    def _audit_contact_energy(self,original,*bodies):
        change=float(original-sum(self._contact_kinetic(b) for b in bodies))
        if not math.isfinite(change):
            raise FloatingPointError('nonfinite contact kinetic energy')
        if change>=0:
            self.contact_dissipation_j+=change
            return change
        self.contact_numerical_gain_j+=-change
        return 0.

    @property
    def unresolved_contact_dissipation_j(self):
        return max(0.,self.contact_dissipation_j-self.contact_thermalized_j)

    def angular_momentum(self,origin=(0.,0.,0.)):
        """Total orbital plus rigid spin angular momentum of dynamic bodies."""
        ref=np.asarray(origin,dtype=float)
        if ref.shape!=(3,) or not np.isfinite(ref).all():
            raise ValueError('angular-momentum origin must be finite XYZ')
        total=v3()
        for b in self.bodies.values():
            if not b.static:
                total+=np.cross(b.position-ref,b.mass*b.velocity)
                total+=b.inertia_world@b.angular_velocity
        return total

    @property
    def unresolved_grasp_damping_j(self):
        """Damped spring energy not credited to real ThermalNodes [J]."""
        return max(0.,self.grasp_damping_heat_j-self.grasp_thermalized_j)

    def grasp_potential_energy(self):
        """Stored elastic Joules, excluding motors, damping and thermal heat."""
        return sum(self._grasp_elastic_energy(g) for g in self.grasps)
    def contact_material(self,body,world_point):
        """Query the contacting voxel's material instead of body's fallback tag.

        The single-point voxel narrowphase does not expose exact face indices;
        nearest occupied cell is a bounded-resolution material sample.
        """
        solid=self.voxel_shapes.get(body.id)
        if solid is None:
            return body.material
        local=rotation_matrix(body.orientation).T@(np.asarray(world_point)-body.position)
        return solid.material_near(local)

    @staticmethod
    def broadphase(bodies):
        """1D sweep-and-prune x intervals plus y/z overlap pruning.
        Worst case O(n²) for extreme density; sparse scenes subquadratic.
        """
        ordered=sorted(bodies,key=lambda b:b.position[0]-b.radius)
        active=[]
        for a in ordered:
            left=a.position[0]-a.radius
            active=[b for b in active if b.position[0]+b.radius>=left]
            for b in active:
                if a.static and b.static:continue
                span=a.radius+b.radius
                if abs(a.position[1]-b.position[1])>span:continue
                if abs(a.position[2]-b.position[2])>span:continue
                yield b,a
            active.append(a)
    @staticmethod
    def _collision(a,b,n,restitution=.12,friction=.6,slop=.001):
        """n points from a to b. Impulse-based normal+friction correction."""
        im=a.inv_mass+b.inv_mass
        if im==0:return 0.,np.zeros(3)
        rv=b.velocity-a.velocity
        vn=np.dot(rv,n)
        jn=-(1+restitution)*min(vn,0.)/im
        impulse=jn*n
        applied=-impulse.copy()
        a.velocity-=impulse*a.inv_mass;b.velocity+=impulse*b.inv_mass
        ra=n*a.radius;rb=-n*b.radius
        rv=(b.velocity+np.cross(b.angular_velocity,rb))-(a.velocity+np.cross(a.angular_velocity,ra))
        tangent=rv-np.dot(rv,n)*n
        vt=np.linalg.norm(tangent)
        if vt>1e-12:
            t=tangent/vt
            eff=im+a.inv_inertia*np.linalg.norm(np.cross(ra,t))**2+b.inv_inertia*np.linalg.norm(np.cross(rb,t))**2
            jt=min(friction*jn,vt/max(eff,1e-12))
            impulse_t=-jt*t
            applied-=impulse_t
            a.velocity-=impulse_t*a.inv_mass;b.velocity+=impulse_t*b.inv_mass
            a.angular_velocity-=a.inv_inertia*np.cross(ra,impulse_t)
            b.angular_velocity+=b.inv_inertia*np.cross(rb,impulse_t)
        return float(jn),applied
    @staticmethod
    def _shape_impulse(a,b,normal,point,penetration,restitution,friction):
        """One-point impulse with rotational effective mass at the actual voxel contact."""
        inv_a=a.inv_mass
        inv_b=0. if b is None else b.inv_mass
        if inv_a+inv_b==0:return 0.,0.,np.zeros(3)
        inverse_a=a.inv_inertia_world
        inverse_b=np.zeros((3,3)) if b is None else b.inv_inertia_world
        # A->B normal correction. Recompute the moment arms *after* moving
        # centres, so the impulse acts at the same world contact location.
        correction=max(0.,penetration-1e-5)/(inv_a+inv_b)
        a.position-=normal*correction*inv_a
        if b is not None:b.position+=normal*correction*inv_b
        ra=point-a.position
        rb=np.zeros(3) if b is None else point-b.position
        vel_a=a.velocity+np.cross(a.angular_velocity,ra)
        vel_b=np.zeros(3) if b is None else b.velocity+np.cross(b.angular_velocity,rb)
        relative=vel_b-vel_a
        speed=float(relative @ normal)
        def effective(direction):
            ta=np.cross(ra,direction)
            tb=np.cross(rb,direction)
            return inv_a+inv_b+float(ta @ inverse_a @ ta+tb @ inverse_b @ tb)
        jn=0.
        applied=np.zeros(3)
        if speed < 0:
            jn=-(1.+restitution)*speed/effective(normal)
            impulse=jn*normal
            applied-=impulse
            a.velocity-=impulse*inv_a
            a.angular_velocity-=inverse_a @ np.cross(ra,impulse)
            if b is not None:
                b.velocity+=impulse*inv_b
                b.angular_velocity+=inverse_b @ np.cross(rb,impulse)
            vel_a=a.velocity+np.cross(a.angular_velocity,ra)
            vel_b=np.zeros(3) if b is None else b.velocity+np.cross(b.angular_velocity,rb)
            vt=vel_b-vel_a
            vt=vt-(vt @ normal)*normal
            length=float(np.linalg.norm(vt))
            if length>1e-12 and jn>0:
                tangent=vt/length
                jt=min(friction*jn,length/effective(tangent))
                impulse=-jt*tangent
                applied-=impulse
                a.velocity-=impulse*inv_a
                a.angular_velocity-=inverse_a @ np.cross(ra,impulse)
                if b is not None:
                    b.velocity+=impulse*inv_b
                    b.angular_velocity+=inverse_b @ np.cross(rb,impulse)
        return float(jn),speed,applied

    def _record_contact(self, contact, impulse_on_a, duration_s, substep_index):
        contact.impulse_on_a=impulse_on_a.copy()
        contact.duration_s=duration_s
        contact.substep_index=substep_index
        a=self.bodies[contact.a]
        contact.point_a_local=rotation_matrix(a.orientation).T@(contact.point-a.position)
        contact.geometry_revision_a=a.geometry_revision
        if contact.b is not None:
            b=self.bodies[contact.b]
            contact.point_b_local=rotation_matrix(b.orientation).T@(contact.point-b.position)
            contact.geometry_revision_b=b.geometry_revision
        self.last_contacts.append(contact)

    def step_ballistic_ccd(self,dt,*,max_events=128):
        """Analytic event-driven sphere impacts in restricted ballistic worlds."""
        from .continuous_collisions import step_ballistic_spheres
        return step_ballistic_spheres(self,dt,max_events=max_events)

    def step(self,dt,substeps=1):
        positive(dt,'dt')
        if isinstance(substeps, (bool, np.bool_)) or not isinstance(substeps, (int, np.integer)) or substeps < 1:
            raise ValueError('substeps must be a positive integer')
        self.last_contacts=[]
        self.last_grasp_damping_j={}
        self.grasp_damping_processed=False
        h=dt/substeps
        for grasp in self.grasps:
            im=self.bodies[grasp.a].inv_mass+self.bodies[grasp.b].inv_mass
            # Explicit spring stability bound. The model permits very soft
            # grasps at coarse steps, but refuses silently exploding springs.
            if h*math.sqrt(grasp.stiffness_n_m*im)>.4:
                raise RuntimeError('grasp spring requires more mechanics substeps')
        # A force/torque supplied before step() acts over the full caller time step,
        # not only the first numerical substep. Joint forces are recalculated at
        # every substep, while externally accumulated loads are consumed once.
        external_forces={key: b.force.copy() for key,b in self.bodies.items()}
        external_torques={key: b.torque.copy() for key,b in self.bodies.items()}
        for substep_index in range(substeps):
            for key,b in self.bodies.items():
                b.force[:]=external_forces[key]
                b.torque[:]=external_torques[key]
            for j in self.joints:
                a,b=self.bodies[j.a],self.bodies[j.b]
                r=b.position-a.position
                d=np.linalg.norm(r)
                if d<=1e-12:continue
                n=r/d;v=np.dot(b.velocity-a.velocity,n)
                f=(j.stiffness*(d-j.length)+j.damping*v)*n
                if not a.static:a.force+=f
                if not b.static:b.force-=f
            broken_grasps=[]
            for grasp in self.grasps:
                if self.grasp_force(grasp,dt_s=h):
                    broken_grasps.append(grasp.id)
            if broken_grasps:
                for link in self.grasps:
                    if link.id in broken_grasps:
                        self.grasp_unresolved_release_energy_j+=self._grasp_elastic_energy(link)
                self.grasps=[g for g in self.grasps if g.id not in broken_grasps]
            for key,b in self.bodies.items():
                if b.static:
                    b.force[:]=0;b.torque[:]=0;continue
                original_position=b.position.copy()
                original_angular_velocity=b.angular_velocity.copy()
                b.velocity+=(self.gravity+b.force/b.mass)*h
                b.position+=b.velocity*h
                # The world-frame Euler equation for a rotated nonspherical
                # solid is I*omega_dot = torque - omega x (I*omega).
                # Omitting the gyroscopic term creates angular momentum from
                # nothing as an asymmetric voxel rotates in empty space.
                # Spheres keep the old isotropic fast path.
                if b.inertia_local is None:
                    b.angular_velocity+=b.inv_inertia_world @ b.torque*h
                else:
                    inertia=b.inertia_world
                    gyroscopic=np.cross(b.angular_velocity,
                                       inertia@b.angular_velocity)
                    b.angular_velocity+=np.linalg.solve(
                        inertia,b.torque-gyroscopic)*h
                # rotation quaternion qdot = 0.5 * [0, omega] * q
                w,x,y,z=b.orientation;wx,wy,wz=b.angular_velocity
                dq=.5*np.array([-wx*x-wy*y-wz*z,
                     wx*w+wy*z-wz*y, -wx*z+wy*w+wz*x, wx*y-wy*x+wz*w])*h
                b.orientation+=dq
                b.orientation/=max(np.linalg.norm(b.orientation),1e-12)
                # Only PRE-STEP externally supplied loads belong in this
                # work ledger. Springs, joint forces and gravity are separate
                # internal/conservative owners; collision corrections are
                # not used to manufacture an external work amount.
                travel=b.position-original_position
                self.external_load_work_j+=float(
                    np.dot(external_forces[key],travel)+
                    np.dot(external_torques[key],
                           (original_angular_velocity+b.angular_velocity)*(.5*h)))
                self.gravity_work_j+=float(b.mass*np.dot(self.gravity,travel))
                b.force[:]=0;b.torque[:]=0
                if self.terrain_sampler is not None:
                    if b.id in self.voxel_shapes:
                        hit=terrain_ground_contact(b,self.voxel_shapes[b.id],self.terrain_sampler)
                        if hit is not None:
                            depth,point,up,ground_material=hit
                            material=self.contact_material(b,point)
                            pair=contact_coefficients(material,ground_material)
                            before_collision=self._contact_kinetic(b)
                            impulse,speed,applied=self._shape_impulse(b,None,-up,point,depth,
                                                                      pair.restitution,pair.friction)
                            loss=self._audit_contact_energy(before_collision,b)
                            self._record_contact(Contact(b.id,None,impulse,point,up,
                                                              speed,material,ground_material,
                                                              dissipated_energy_j=loss),applied,h,substep_index)
                    else:
                        sample=self.terrain_sampler(float(b.position[0]),float(b.position[1]))
                        up=np.asarray(sample.normal,dtype=float)
                        origin=v3(b.position[0],b.position[1],sample.height_m)
                        signed_distance=float(np.dot(b.position-origin,up))
                        depth=b.radius-signed_distance
                        if depth>0:
                            point=b.position-up*b.radius
                            pair=contact_coefficients(b.material,sample.material)
                            before_collision=self._contact_kinetic(b)
                            impulse,speed,applied=self._shape_impulse(b,None,-up,point,depth,
                                                                      pair.restitution,pair.friction)
                            loss=self._audit_contact_energy(before_collision,b)
                            self._record_contact(Contact(b.id,None,impulse,point,up,
                                                              speed,b.material,sample.material,
                                                              dissipated_energy_j=loss),applied,h,substep_index)
                elif b.id in self.voxel_shapes:
                    ground_hit=ground_contact(b,self.voxel_shapes[b.id],self.ground_z)
                    if ground_hit is not None:
                        depth, point=ground_hit
                        # For static ground, use normal pointing from body to ground.
                        # This is equivalent to a body->world contact with n=-Z.
                        material=self.contact_material(b,point)
                        pair=contact_coefficients(material,self.ground_material)
                        before_collision=self._contact_kinetic(b)
                        impulse,speed,applied=self._shape_impulse(b,None,-v3(0,0,1),point,depth,
                                                                  pair.restitution,pair.friction)
                        loss=self._audit_contact_energy(before_collision,b)
                        self._record_contact(Contact(b.id,None,impulse,point,v3(0,0,1),speed,material,self.ground_material,
                                                          dissipated_energy_j=loss),applied,h,substep_index)
                else:
                    penetration=(self.ground_z+b.radius)-b.position[2]
                    if penetration>0:
                        before_collision=self._contact_kinetic(b)
                        b.position[2]+=penetration
                        vn=b.velocity[2]
                        impulse=0.
                        applied=np.zeros(3)
                        if vn<0:
                            pair=contact_coefficients(b.material,self.ground_material)
                            impulse=-(1.+pair.restitution)*vn*b.mass
                            applied[2]=impulse
                            b.velocity[2]=-pair.restitution*vn
                            contact_r=v3(0,0,-b.radius)
                            vt=b.velocity+np.cross(b.angular_velocity,contact_r)
                            vt[2]=0
                            speed=np.linalg.norm(vt)
                            if speed>1e-12:
                                t=vt/speed
                                friction=min(pair.friction*impulse,speed/(b.inv_mass+b.inv_inertia*b.radius**2))
                                fi=-friction*t
                                applied+=fi
                                b.velocity+=fi*b.inv_mass
                                b.angular_velocity+=b.inv_inertia*np.cross(contact_r,fi)
                        loss=self._audit_contact_energy(before_collision,b)
                        self._record_contact(Contact(b.id,None,impulse,b.position-v3(0,0,b.radius),v3(0,0,1),-vn,
                                                          dissipated_energy_j=loss),applied,h,substep_index)
            for a,b in self.broadphase(self.bodies.values()):
                shape_a=self.voxel_shapes.get(a.id)
                shape_b=self.voxel_shapes.get(b.id)
                if shape_a is not None or shape_b is not None:
                    if shape_a is not None and shape_b is not None:
                        contact=voxel_voxel_contact(a,shape_a,b,shape_b)
                    elif shape_a is not None:
                        contact=voxel_sphere_contact(a,shape_a,b)
                    else:
                        hit=voxel_sphere_contact(b,shape_b,a)
                        contact=None if hit is None else (hit[0],-hit[1],hit[2])
                    if contact is None:continue
                    depth,n,point=contact
                    material_a=self.contact_material(a,point)
                    material_b=self.contact_material(b,point)
                    pair=contact_coefficients(material_a,material_b)
                    before_collision=self._contact_kinetic(a)+self._contact_kinetic(b)
                    impulse,speed,applied=self._shape_impulse(a,b,n,point,depth,
                                                              pair.restitution,pair.friction)
                    loss=self._audit_contact_energy(before_collision,a,b)
                    self._record_contact(Contact(a.id,b.id,impulse,point,n,speed,material_a,material_b,
                                                          dissipated_energy_j=loss),applied,h,substep_index)
                    continue
                r=b.position-a.position; dist=np.linalg.norm(r)
                penetration=a.radius+b.radius-dist
                if penetration<=0:continue
                n=r/dist if dist>1e-12 else v3(1,0,0)
                im=a.inv_mass+b.inv_mass
                if im>0:
                    move=max(0.,penetration-.0001)/im
                    a.position-=n*move*a.inv_mass
                    b.position+=n*move*b.inv_mass
                rel=float(np.dot(b.velocity-a.velocity,n))
                pair=contact_coefficients(a.material,b.material)
                before_collision=self._contact_kinetic(a)+self._contact_kinetic(b)
                imp,applied=self._collision(a,b,n,pair.restitution,pair.friction)
                loss=self._audit_contact_energy(before_collision,a,b)
                self._record_contact(Contact(a.id,b.id,imp,a.position+n*a.radius,n,rel,
                                                  dissipated_energy_j=loss),applied,h,substep_index)
        return self.last_contacts
    def to_dict(self):return dict(ground_z=self.ground_z,ground_material=self.ground_material,gravity=serial(self.gravity),bodies=[b.as_dict() for b in self.bodies.values()],joints=[vars(j) for j in self.joints],grasps=[g.to_dict() for g in self.grasps],grasp_damping_heat_j=self.grasp_damping_heat_j,grasp_unresolved_release_energy_j=self.grasp_unresolved_release_energy_j,grasp_thermalized_j=self.grasp_thermalized_j,
            external_load_work_j=self.external_load_work_j,
            gravity_work_j=self.gravity_work_j,
            contact_dissipation_j=self.contact_dissipation_j,
            contact_numerical_gain_j=self.contact_numerical_gain_j,
            contact_thermalized_j=self.contact_thermalized_j)
    @classmethod
    def from_dict(cls,data):
        x=cls(data.get('gravity',[0,0,-G]),data['ground_z'],data.get('ground_material','soil'))
        for b in data['bodies']:x.add(Body.from_dict(b))
        for j in data.get('joints',[]):x.joint(DistanceJoint(**j))
        for g in data.get('grasps',[]):x.add_grasp(GraspConstraint.from_dict(g))
        for key in ('grasp_damping_heat_j','grasp_unresolved_release_energy_j'):
            value=float(data.get(key,0.))
            if not math.isfinite(value) or value<0:
                raise ValueError('invalid grasp energy owner')
            setattr(x,key,value)
        x.grasp_thermalized_j=float(data.get('grasp_thermalized_j',0.))
        if (not math.isfinite(x.grasp_thermalized_j) or
            x.grasp_thermalized_j<0 or
            x.grasp_thermalized_j>x.grasp_damping_heat_j+
                max(1e-10,1e-12*x.grasp_damping_heat_j)):
            raise ValueError('invalid thermalized grasp damping energy')
        for key in ('external_load_work_j','gravity_work_j'):
            value=float(data.get(key,0.))
            if not math.isfinite(value):
                raise ValueError('invalid external/gravity work integral')
            setattr(x,key,value)
        for key in ('contact_dissipation_j','contact_numerical_gain_j'):
            value=float(data.get(key,0.))
            if not math.isfinite(value) or value<0:
                raise ValueError('invalid contact kinetic energy owner')
            setattr(x,key,value)
        x.contact_thermalized_j=float(data.get('contact_thermalized_j',0.))
        if (not math.isfinite(x.contact_thermalized_j) or
            x.contact_thermalized_j<0 or
            x.contact_thermalized_j>x.contact_dissipation_j+
                max(1e-10,1e-12*x.contact_dissipation_j)):
            raise ValueError('invalid thermalized contact energy owner')
        return x
