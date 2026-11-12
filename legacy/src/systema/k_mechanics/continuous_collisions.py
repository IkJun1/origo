"""Event-driven continuous-time ballistic collision for sphere-only scenes.

Trajectories between events are exact constant-acceleration parabolas.
Pair time of impact solves the squared distance quartic (including the
relative acceleration of a dynamic sphere against a fixed sphere).
Ground time of impact solves the vertical quadratic. At event time the
existing sphere normal/friction impulse law is applied, not at the end
of an already-penetrating broad time step.

This is deliberately restricted: no active external force/torque, joints,
voxel geometry, dynamic curved terrain or moving static colliders. It
does NOT claim general convex CCD or soft-body contact/constraint solving.
"""
from __future__ import annotations
import math
import numpy as np
from systema.m_matter.materials import contact_coefficients
from systema.k_mechanics.mechanics import Body,Contact,Mechanics


def sphere_pair_toi(a,b,gravity,horizon):
    """First approaching contact in [0, horizon]; None for no intersection."""
    p=b.position-a.position
    v=b.velocity-a.velocity
    acceler=np.asarray(gravity)*(float(not b.static)-float(not a.static))
    half=.5*acceler
    radius=a.radius+b.radius
    c=float(p@p-radius*radius)
    if c < -1e-7:
        raise ValueError('overlapping sphere start is unsupported by ballistic CCD')
    if c<=1e-10 and float(p@v)<-1e-9:
        return 0.
    coef=np.array([half@half,2*(half@v),
                   v@v+2*(p@half),2*(p@v),c],dtype=float)
    if not np.isfinite(coef).all():
        raise FloatingPointError('ballistic sphere impact polynomial overflow')
    first=np.flatnonzero(np.abs(coef)>1e-15)
    if not len(first):
        return None
    roots=np.roots(coef[first[0]:])
    candidates=[]
    for root in roots:
        if abs(root.imag)>1e-7:
            continue
        t=float(root.real)
        if t< -1e-10 or t>horizon+1e-10:
            continue
        t=max(0.,min(horizon,t))
        sep=p+v*t+half*t*t
        closing=v+acceler*t
        if float(sep@closing)<-1e-9:
            candidates.append(t)
    return min(candidates) if candidates else None


def flat_ground_toi(body,gravity_z,ground_z,horizon):
    if body.static:
        return None
    gap=float(body.position[2]-body.radius-ground_z)
    if gap< -1e-7:
        raise ValueError('ballistic sphere starts below flat ground')
    vz=float(body.velocity[2])
    g=float(gravity_z)
    if gap<=1e-10 and vz<-1e-9:
        return 0.
    coef=[.5*g,vz,gap]
    while len(coef)>1 and abs(coef[0])<1e-15:
        coef.pop(0)
    roots=np.roots(coef)
    candidates=[]
    for root in roots:
        if abs(root.imag)>1e-7:
            continue
        t=float(root.real)
        if -1e-10<=t<=horizon+1e-10 and vz+g*t<-1e-9:
            candidates.append(max(0.,min(horizon,t)))
    return min(candidates) if candidates else None


def _advance(bodies,gravity,seconds):
    for body in bodies.values():
        if body.static:
            continue
        body.position+=body.velocity*seconds+.5*gravity*seconds**2
        body.velocity+=gravity*seconds
        omega=np.asarray(body.angular_velocity,dtype=float)
        speed=float(np.linalg.norm(omega))
        if speed>0:
            theta=speed*seconds*.5
            q=np.array([math.cos(theta),*(omega/speed*math.sin(theta))])
            old=body.orientation
            w,x,y,z=q
            w2,x2,y2,z2=old
            body.orientation=np.array([
                w*w2-x*x2-y*y2-z*z2,
                w*x2+x*w2+y*z2-z*y2,
                w*y2-x*z2+y*w2+z*x2,
                w*z2+x*y2-y*x2+z*w2])
            body.orientation/=np.linalg.norm(body.orientation)


def step_ballistic_spheres(mechanics,dt,max_events=128):
    if (not math.isfinite(float(dt)) or dt<=0 or
        isinstance(max_events,bool) or type(max_events) is not int
        or max_events<1 or max_events>10000):
        raise ValueError('invalid ballistic CCD dt or event budget')
    if mechanics.terrain_sampler is not None or mechanics.voxel_shapes or mechanics.joints:
        raise RuntimeError('ballistic CCD supports flat-ground, jointless spheres only')
    if any(np.any(b.force) or np.any(b.torque) for b in mechanics.bodies.values()):
        raise RuntimeError('ballistic CCD requires no active external force or torque')
    if any(b.static and np.linalg.norm(b.velocity)>0 for b in mechanics.bodies.values()):
        raise RuntimeError('ballistic CCD requires fixed stationary obstacles')
    # Snapshot shadow bodies, commit only if the entire solver succeeds.
    bodies={key:Body.from_dict(b.as_dict()) for key,b in mechanics.bodies.items()}
    ids=list(bodies)
    gravity=np.asarray(mechanics.gravity,dtype=float)
    if gravity.shape!=(3,) or not np.isfinite(gravity).all():
        raise ValueError('invalid ballistic gravity')
    remaining=float(dt)
    events=[]
    for _ in range(max_events+1):
        if remaining<=1e-13:
            break
        t_first=remaining
        collision=None
        for i,key in enumerate(ids):
            a=bodies[key]
            if not a.static:
                t=flat_ground_toi(a,gravity[2],mechanics.ground_z,remaining)
                if t is not None and t<t_first-1e-13:
                    t_first=t;collision=('ground',key,None)
            for other in ids[i+1:]:
                b=bodies[other]
                if a.static and b.static:
                    continue
                t=sphere_pair_toi(a,b,gravity,remaining)
                if t is not None and t<t_first-1e-13:
                    t_first=t;collision=('pair',key,other)
        _advance(bodies,gravity,t_first)
        remaining-=t_first
        if collision is None:
            break
        kind,aid,bid=collision
        a=bodies[aid]
        if kind=='ground':
            point=a.position-np.array([0.,0.,a.radius])
            pair=contact_coefficients(a.material,mechanics.ground_material)
            # At the exact impact time the current approach speed is the real one.
            impulse,speed,_=Mechanics._shape_impulse(
                a,None,np.array([0.,0.,-1.]),point,0.,pair.restitution*max(0.,-float(a.velocity[2])),
                pair.friction)
            if impulse>0:
                events.append(Contact(aid,None,impulse,point.copy(),
                                      np.array([0.,0.,1.]),speed,
                                      a.material,mechanics.ground_material))
        else:
            b=bodies[bid]
            delta=b.position-a.position
            dist=float(np.linalg.norm(delta))
            n=delta/dist if dist>1e-12 else np.array([1.,0.,0.])
            rel=float((b.velocity-a.velocity)@n)
            pair=contact_coefficients(a.material,b.material)
            impulse,_=Mechanics._collision(a,b,n,pair.restitution*max(0.,-rel),pair.friction)
            if impulse>0:
                events.append(Contact(aid,bid,impulse,
                    (a.position+n*a.radius).copy(),n.copy(),rel,
                    a.material,b.material))
        if len(events)>=max_events and remaining>1e-13:
            raise RuntimeError('ballistic CCD event budget exhausted; no state committed')
    else:
        raise RuntimeError('ballistic CCD event loop exceeded; no state committed')
    if any(not np.isfinite(b.position).all() or not np.isfinite(b.velocity).all()
           or b.position[2]<mechanics.ground_z+b.radius-1e-7
           for b in bodies.values() if not b.static):
        raise FloatingPointError('ballistic integration generated invalid ground penetration')
    # A successful, complete collision trace is committed atomically to
    # authoritative bodies; all failures above preserve Mechanics byte-for-byte.
    for key,body in bodies.items():
        original=mechanics.bodies[key]
        original.position=body.position
        original.velocity=body.velocity
        original.angular_velocity=body.angular_velocity
        original.orientation=body.orientation
        original.force[:]=0
        original.torque[:]=0
    mechanics.last_contacts=events
    return events
