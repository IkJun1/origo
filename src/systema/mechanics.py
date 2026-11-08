"""Working CPU rigid-body reference solver: semi-implicit Euler; sphere contacts,
plane contact, restitution, Coulomb friction, compliant distance joints.
Not an engineering-grade universal convex/concave collision solver.
"""
from __future__ import annotations
from dataclasses import dataclass,field
import numpy as np
from .vec import v3,normalized,serial
from .materials import get_material
from .units import G,positive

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
    def __post_init__(self):
        self.position=np.array(self.position,dtype=float)
        self.velocity=np.array(self.velocity,dtype=float)
        self.angular_velocity=np.array(self.angular_velocity,dtype=float)
        self.orientation=np.array(self.orientation,dtype=float)
        self.orientation/=np.linalg.norm(self.orientation)
        self.force=np.array(self.force,dtype=float)
        self.torque=np.array(self.torque,dtype=float)
        positive(self.radius,'radius');positive(self.mass,'mass');get_material(self.material)
    @property
    def inv_mass(self):return 0. if self.static else 1./self.mass
    @property
    def volume(self):return 4./3.*np.pi*self.radius**3
    @property
    def inv_inertia(self):return 0. if self.static else 2.5/(self.mass*self.radius*self.radius)
    def apply_force_at_point(self,force,point):
        force=np.asarray(force,dtype=float);point=np.asarray(point,dtype=float)
        self.force+=force
        self.torque+=np.cross(point-self.position,force)
    def as_dict(self):
        return dict(id=self.id,position=serial(self.position),velocity=serial(self.velocity),
            radius=self.radius,mass=self.mass,material=self.material,static=self.static,
            angular_velocity=serial(self.angular_velocity),orientation=serial(self.orientation),force=serial(self.force),torque=serial(self.torque),
            charge=self.charge,temperature=self.temperature,geometry_revision=self.geometry_revision)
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
class Contact:
    a:str
    b:str|None
    impulse:float
    point:np.ndarray
    normal:np.ndarray
    relative_speed:float

class Mechanics:
    def __init__(self,gravity=None,ground_z=0.,ground_material='soil'):
        self.gravity=np.array(v3(0,0,-G) if gravity is None else gravity,dtype=float)
        self.ground_z=ground_z
        self.ground_material=ground_material
        self.bodies:dict[str,Body]={}
        self.joints:list[DistanceJoint]=[]
        self.last_contacts:list[Contact]=[]
    def add(self,b:Body):
        if b.id in self.bodies:raise ValueError('duplicate body id')
        self.bodies[b.id]=b
        return b
    def joint(self,j:DistanceJoint):
        if j.a not in self.bodies or j.b not in self.bodies:raise ValueError('unknown joint body')
        self.joints.append(j)
    def kinetic_energy(self):return sum(.5*b.mass*np.dot(b.velocity,b.velocity)+.5*(1/b.inv_inertia)*np.dot(b.angular_velocity,b.angular_velocity) for b in self.bodies.values() if not b.static)
    def momentum(self):return sum((b.mass*b.velocity for b in self.bodies.values() if not b.static),start=v3())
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
        if im==0:return 0.
        rv=b.velocity-a.velocity
        vn=np.dot(rv,n)
        jn=-(1+restitution)*min(vn,0.)/im
        impulse=jn*n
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
            a.velocity-=impulse_t*a.inv_mass;b.velocity+=impulse_t*b.inv_mass
            a.angular_velocity-=a.inv_inertia*np.cross(ra,impulse_t)
            b.angular_velocity+=b.inv_inertia*np.cross(rb,impulse_t)
        return float(jn)
    def step(self,dt,substeps=1):
        positive(dt,'dt')
        if isinstance(substeps, (bool, np.bool_)) or not isinstance(substeps, (int, np.integer)) or substeps < 1:
            raise ValueError('substeps must be a positive integer')
        self.last_contacts=[]
        h=dt/substeps
        # A force/torque supplied before step() acts over the full caller time step,
        # not only the first numerical substep. Joint forces are recalculated at
        # every substep, while externally accumulated loads are consumed once.
        external_forces={key: b.force.copy() for key,b in self.bodies.items()}
        external_torques={key: b.torque.copy() for key,b in self.bodies.items()}
        for _ in range(substeps):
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
            for b in self.bodies.values():
                if b.static:
                    b.force[:]=0;b.torque[:]=0;continue
                b.velocity+=(self.gravity+b.force/b.mass)*h
                b.position+=b.velocity*h
                b.angular_velocity+=b.torque*b.inv_inertia*h
                # rotation quaternion qdot = 0.5 * [0, omega] * q
                w,x,y,z=b.orientation;wx,wy,wz=b.angular_velocity
                dq=.5*np.array([-wx*x-wy*y-wz*z,
                     wx*w+wy*z-wz*y, -wx*z+wy*w+wz*x, wx*y-wy*x+wz*w])*h
                b.orientation+=dq
                b.orientation/=max(np.linalg.norm(b.orientation),1e-12)
                b.force[:]=0;b.torque[:]=0
                penetration=(self.ground_z+b.radius)-b.position[2]
                if penetration>0:
                    b.position[2]+=penetration
                    vn=b.velocity[2]
                    impulse=0.
                    if vn<0:
                        impulse=-(1.12)*vn*b.mass
                        b.velocity[2]=-0.12*vn
                        # Coulomb tangential impulse at sphere-ground contact,
                        # including angular inertia (rolling resistance of the contact).
                        contact_r=v3(0,0,-b.radius)
                        vt=b.velocity+np.cross(b.angular_velocity,contact_r)
                        vt[2]=0
                        speed=np.linalg.norm(vt)
                        if speed>1e-12:
                            t=vt/speed
                            friction=min(.6*impulse,speed/(b.inv_mass+b.inv_inertia*b.radius**2))
                            fi=-friction*t
                            b.velocity+=fi*b.inv_mass
                            b.angular_velocity+=b.inv_inertia*np.cross(contact_r,fi)
                    self.last_contacts.append(Contact(b.id,None,impulse,b.position-v3(0,0,b.radius),v3(0,0,1),-vn))
            for a,b in self.broadphase(self.bodies.values()):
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
                e=min(.6,.08+.05*float(get_material(a.material).friction+get_material(b.material).friction))
                f=min(get_material(a.material).friction,get_material(b.material).friction)
                imp=self._collision(a,b,n,e,f)
                self.last_contacts.append(Contact(a.id,b.id,imp,a.position+n*a.radius,n,rel))
        return self.last_contacts
    def to_dict(self):return dict(ground_z=self.ground_z,ground_material=self.ground_material,gravity=serial(self.gravity),bodies=[b.as_dict() for b in self.bodies.values()],joints=[vars(j) for j in self.joints])
    @classmethod
    def from_dict(cls,data):
        x=cls(data.get('gravity',[0,0,-G]),data['ground_z'],data.get('ground_material','soil'))
        for b in data['bodies']:x.add(Body.from_dict(b))
        for j in data.get('joints',[]):x.joint(DistanceJoint(**j))
        return x
