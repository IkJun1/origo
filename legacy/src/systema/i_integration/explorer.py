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
    # Up to 0.25 s so a browser can keep the World at real time when a request takes longer.
    if not math.isfinite(dt) or not .01<=dt<=.25:
        raise ValueError("drive duration must be 0.01..0.25 s")
    body=sim.world.mechanics.bodies.get(AVATAR_ID)
    if body is None or body.static:
        raise ValueError("explorer physical body is unavailable")
    desired=move*3.5
    # Horizontal servo acceleration at most 14 m/s² when driving (no runaway impulses on fast key
    # reversal) and 25 m/s² when braking with no input, so releasing the keys stops within ~0.15 s.
    # Servo effort is mechanically applied through the same body force vector, and it is
    # re-applied before every physics step from the current velocity (a step consumes loads;
    # applying it once used to act on only the first 0.02 s of the window).
    limit=14. if magnitude>1e-6 else 25.
    step=min(.02,dt)
    jump=[payload['jump']]

    def servo(candidate):
        avatar=candidate.world.mechanics.bodies[AVATAR_ID]
        dv=desired-avatar.velocity[:2]
        acceleration=dv/step
        size=float(np.linalg.norm(acceleration))
        if size>limit:
            acceleration*=limit/size
        avatar.force[:2]+=avatar.mass*acceleration
        if jump[0]:
            jump[0]=False
            world=candidate.world
            ground=(world.terrain.height(avatar.position[0],avatar.position[1])
                    if world.terrain is not None else world.mechanics.ground_z)
            if avatar.position[2]-avatar.radius-ground<.11 and avatar.velocity[2]<.6:
                avatar.velocity[2]+=3.5
    return sim.transactional_advance(
        dt,dt=step,max_steps=13,trace_entries=96,before_step=servo)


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
