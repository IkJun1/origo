"""Observer-controlled reference character; actual CPU rigid-body owner.

This is NOT an anatomical human or System C organism. Its spherical
collision body is authoritative; the viewer draws a clearly labeled
nonphysical humanoid silhouette and uses browser camera controls.
Only authenticated localhost observer actions may steer this body.
"""
from __future__ import annotations

import math

import numpy as np

from systema.k_mechanics.mechanics import Body

AVATAR_ID = "explorer_avatar"


def ensure_explorer(sim):
    """Install one real physical mass without changing original scenario factories."""
    world = sim.world
    if AVATAR_ID in world.mechanics.bodies:
        return world.mechanics.bodies[AVATAR_ID]
    x,y=64.,59.5
    # Start just above the actual sphere/terrain contact: no visible
    # mid-air drop when the user switches into first-person view.
    z=(world.terrain.height(x,y) if world.terrain else world.mechanics.ground_z)+.365
    body=Body(AVATAR_ID,(x,y,z),radius=.34,mass=70.,material='flesh')
    world.add_body(body)
    return body


def drive_explorer(sim, payload):
    """Bounded servo force and one finite physical integration for keyboard play.

    This returns a new candidate simulator. PD servo is a limited reference
    locomotion actuator, NOT a biophysical muscle, human gait or teleport.
    """
    if set(payload)!={'move','seconds','jump'}:
        raise ValueError("drive needs exactly move, seconds and jump")
    move=np.asarray(payload['move'],dtype=float)
    if move.shape!=(2,) or not np.isfinite(move).all():
        raise ValueError("move must be finite planar vector")
    magnitude=float(np.linalg.norm(move))
    if magnitude>1.000001:
        raise ValueError("move must be a normalized 2D direction")
    if type(payload['jump']) is not bool:
        raise ValueError("jump must be boolean")
    dt=float(payload['seconds'])
    if not math.isfinite(dt) or not .01<=dt<=.12:
        raise ValueError("drive duration must be 0.01..0.12 s")
    body=sim.world.mechanics.bodies.get(AVATAR_ID)
    if body is None or body.static:
        raise ValueError("explorer physical body is unavailable")
    desired=move*3.5
    # Horizontal servo acceleration at most 14 m/s² to prevent runaway
    # impulses when users rapidly reverse key direction. Servo effort is
    # mechanically applied through the same body force vector.
    dv=desired-body.velocity[:2]
    acceleration=np.clip(dv/max(dt,.075),-14.,14.)
    size=float(np.linalg.norm(acceleration))
    if size>14.:
        acceleration*=14./size
    body.force[:2]+=body.mass*acceleration
    if payload['jump']:
        ground=(sim.world.terrain.height(body.position[0],body.position[1])
                if sim.world.terrain is not None else sim.world.mechanics.ground_z)
        if body.position[2]-body.radius-ground<.11 and body.velocity[2]<.6:
            body.velocity[2]+=3.5
    return sim.transactional_advance(
        dt,dt=min(.02,dt),max_steps=10,trace_entries=96)


def push_nearby(sim,payload):
    """Apply equal and opposite impulse-like finite forces for a short step.

    The actor interacts only within radius+1.6 m and never with a fixed
    object. This is a hand-contact *proxy*; true articulated hands and
    contact-located constraints remain System C work.
    """
    if set(payload)!={'target_id','direction'}:
        raise ValueError('interact requires target_id and direction')
    direction=np.asarray(payload['direction'],dtype=float)
    if (direction.shape!=(2,) or not np.isfinite(direction).all() or
        not .5<=float(np.linalg.norm(direction))<=1.000001):
        raise ValueError('interaction direction must be finite normalized 2D')
    world=sim.world
    actor=world.mechanics.bodies.get(AVATAR_ID)
    target=world.mechanics.bodies.get(payload['target_id'])
    if actor is None or target is None or target.id==AVATAR_ID or target.static:
        raise ValueError('target must be a nearby dynamic world body')
    delta=target.position-actor.position
    dist=float(np.linalg.norm(delta))
    if dist>actor.radius+target.radius+1.6 or dist<1e-6:
        raise ValueError('target is out of reach of the explorer')
    planar=delta[:2]
    if float(np.linalg.norm(planar))>1e-6 and np.dot(
        planar/np.linalg.norm(planar),direction)<.45:
        raise ValueError('face the target before interacting')
    # Apply finite opposite forces for one physical step, not teleportation.
    force=np.array([direction[0]*180.,direction[1]*180.,35.])
    target.force+=force
    actor.force-=force
    return sim.transactional_advance(.04,dt=.02,max_steps=2,trace_entries=96)
