"""Body-centred, identity-free physical proximity grasp selection.

The external agent can ask its body to close a gripper but NEVER chooses a
World object ID. The host casts a short ray from a physical surface to the
nearest true occupied solid or analytic sphere boundary, and then attaches
an equal-opposite force-pair spring ONLY at physically reachable surfaces.

This is an abstract body-mounted gripper tool, NOT human anatomy or finger
surface contact mechanics. It cannot grasp free terrain.
"""
from __future__ import annotations
import math
import numpy as np
from systema.k_mechanics.voxel_contacts import rotation_matrix
from systema.o_optics.voxel_vision import cast_voxel_rays


def closest_graspable_surface(world, actor_id, *, reach_m=.15,
                              direction_local=(0.,1.,0.)):
    if actor_id not in world.mechanics.bodies:
        raise ValueError('gripper actor must exist')
    a=world.mechanics.bodies[actor_id]
    if a.static or actor_id in world.geometry:
        raise ValueError('reference gripper requires a dynamic spherical actor')
    reach=float(reach_m)
    if not math.isfinite(reach) or not 0<reach<=.2:
        raise ValueError('reference gripper reach must be finite and <=0.2 m')
    axis=np.asarray(direction_local,dtype=float)
    if axis.shape!=(3,) or not np.isfinite(axis).all() or np.linalg.norm(axis)<=1e-8:
        raise ValueError('gripper axis must be a finite nonzero body-local vector')
    axis=axis/np.linalg.norm(axis)
    ra=axis*a.radius
    rot=rotation_matrix(a.orientation)
    ray=rot@axis
    origin=a.position+rot@ra
    nearest=None
    for b in sorted(world.mechanics.bodies.values(),key=lambda b:b.id):
        if b.id==actor_id:
            continue
        if b.id in world.geometry:
            dist,_,_=cast_voxel_rays(origin,ray.reshape((1,3)),b,
                                     world.geometry[b.id])
            t=float(dist[0])
        else:
            delta=origin-b.position
            dot=float(np.dot(delta,ray))
            disc=dot*dot-(float(delta@delta)-b.radius*b.radius)
            if disc<0:
                continue
            t=-dot-math.sqrt(disc)
        if not math.isfinite(t) or not 1e-7<t<=reach:
            continue
        point=origin+t*ray
        body_anchor=rotation_matrix(b.orientation).T@(point-b.position)
        # Close distance to actual surface, not a sphere's broadphase shell.
        if nearest is None or (t,b.id)<(nearest[0],nearest[1]):
            nearest=(t,b.id,tuple(map(float,ra)),
                     tuple(map(float,body_anchor)))
    return nearest


def command_gripper(world,actor_id,command,*,reach_m=.15):
    """Return a host-only grasp ID or None; target identity never leaves host."""
    if command not in ('close','hold','open'):
        raise ValueError('unknown gripper command')
    active=[g for g in world.mechanics.grasps if g.a==actor_id]
    if command=='open':
        for link in active:
            world.release_grasp(link.id)
        return None
    if active:
        return active[0].id
    if command=='hold':
        return None
    candidate=closest_graspable_surface(world,actor_id,reach_m=reach_m)
    if candidate is None:
        return None
    _,target,actor_anchor,target_anchor=candidate
    link=world.attach_grasp(actor_id,target,
                            actor_anchor_local=actor_anchor,
                            target_anchor_local=target_anchor,
                            initial_gap_m=reach_m)
    return link.id
