"""Opt-in direct-sun geometric occlusion of physically registered World objects.

A single sun direction is externally prescribed. This returns idealized
per-plant direct-light fractions; it does not claim atmospheric radiative
transfer, spectral material transmission or an astronomical ephemeris.
"""
from __future__ import annotations
from dataclasses import dataclass
import math
import numpy as np
from systema.o_optics.voxel_vision import cast_voxel_rays


@dataclass(frozen=True)
class SunlightBoundary:
    sun_direction_xyz:tuple[float,float,float]=(0.5,-0.6,1.)
    max_distance_m:float=80.
    diffuse_fraction:float=.15

    def __post_init__(self):
        v=np.asarray(self.sun_direction_xyz,dtype=float)
        if v.shape!=(3,) or not np.isfinite(v).all() or np.linalg.norm(v)<=1e-12 or v[2]<=0:
            raise ValueError('sunlight direction must be finite and above horizon')
        object.__setattr__(self,'sun_direction_xyz',tuple(map(float,v/np.linalg.norm(v))))
        far=float(self.max_distance_m)
        diffuse=float(self.diffuse_fraction)
        if (not math.isfinite(far) or not .2<=far<=300
            or not math.isfinite(diffuse) or not 0<=diffuse<=1):
            raise ValueError('invalid bounded sunlight tracing parameters')
        object.__setattr__(self,'max_distance_m',far)
        object.__setattr__(self,'diffuse_fraction',diffuse)

    def to_dict(self):
        return dict(sun_direction_xyz=list(self.sun_direction_xyz),
                    max_distance_m=self.max_distance_m,
                    diffuse_fraction=self.diffuse_fraction)

    @classmethod
    def from_dict(cls,record):
        return cls(**record)


def light_factors(world,plants,boundary,plant_colliders=()):
    """Per-plant direct-sun visibility; no truth/plant labels reach the agent."""
    direction=np.asarray(boundary.sun_direction_xyz,dtype=float)
    far=boundary.max_distance_m
    blocked_fraction=boundary.diffuse_fraction
    linked=dict(plant_colliders)
    result={}
    for name,plant in sorted(plants.items()):
        start=np.asarray(plant.position_m,dtype=float)+np.array([0,0,.15])
        if start.shape!=(3,) or not np.isfinite(start).all():
            raise ValueError('invalid sun receptor position')
        blocked=False
        own_body=linked and linked.get(name)
        for body in world.mechanics.bodies.values():
            if body.id==own_body:
                continue
            solid=world.geometry.get(body.id)
            if solid is not None:
                distance,_,_=cast_voxel_rays(start,direction.reshape((1,3)),body,solid)
                if 1e-6<distance[0]<far:
                    blocked=True
                    break
                continue
            oc=start-body.position
            half=float(np.dot(oc,direction))
            disc=half*half-(float(oc@oc)-body.radius**2)
            if disc<0:
                continue
            root=math.sqrt(disc)
            first=-half-root
            second=-half+root
            hit=first if first>1e-6 else second
            if 1e-6<hit<far:
                blocked=True
                break
        if not blocked and world.terrain is not None:
            # Start above the plant's actual physical root. A bounded march
            # can still miss silhouettes smaller than a sampling interval.
            n=max(1,int(math.ceil(far/1.)))
            distances=np.linspace(far/n,far,n)
            samples=start[None,:]+distances[:,None]*direction
            heights=world.terrain.height_many(samples[:,0],samples[:,1])
            if np.any(samples[:,2]<=heights):
                blocked=True
        result[name]=blocked_fraction if blocked else 1.
    return result
