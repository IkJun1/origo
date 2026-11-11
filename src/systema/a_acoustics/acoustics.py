"""Finite-speed acoustic propagation with spherical 1/r pressure attenuation,
optional sphere occlusion. Does not solve full wave PDE or vocal production.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from systema.o_optics.optics import cast_triangle_rays
from systema.o_optics.voxel_vision import cast_voxel_rays

@dataclass
class Sound:
    source:np.ndarray
    emit_time:float
    frequency_hz:float
    amplitude_pa_m:float
    duration_s:float
    def __post_init__(self):self.source=np.asarray(self.source,dtype=float)

class Acoustics:
    def __init__(self,speed=343.,absorption_per_m=.001):
        self.speed=speed;self.absorption_per_m=absorption_per_m;self.events=[]
    def emit(self,sound:Sound):self.events.append(sound)
    def delay(self,sound,listener):return float(np.linalg.norm(sound.source-np.asarray(listener))/self.speed)
    def occlusion(self,src,dst,obstacles,geometry=None,surfaces=()):
        src=np.asarray(src,dtype=float);dst=np.asarray(dst,dtype=float)
        ray=dst-src;length=np.linalg.norm(ray)
        if length<1e-12:return 1.
        d=ray/length;scale=1.
        for b in obstacles:
            q=np.asarray(b.position)-src
            t=np.dot(q,d)
            # The source/receiver's own body must not block its own audio.
            if np.linalg.norm(q)<1e-8 or np.linalg.norm(np.asarray(b.position)-dst)<1e-8:
                continue
            solid=(geometry.get(b.id) if geometry is not None else None)
            if solid is not None:
                # Use the same occupied, oriented cubes as camera and physics;
                # the broadphase sphere is not physical geometry here.
                hit,_,_=cast_voxel_rays(src,d.reshape((1,3)),b,solid)
                if 1e-6<hit[0]<length-1e-6:
                    scale*=.3
                continue
            if 0<t<length and np.dot(q-t*d,q-t*d)<b.radius**2:scale*=.3
        for surface in surfaces:   # deformable boundaries, same revisioned triangles as cameras
            hit,_=cast_triangle_rays(src,d.reshape((1,3)),surface.vertices_m,surface.triangles)
            if 1e-6<hit[0]<length-1e-6:
                scale*=.3
        return scale
    def pressure_at(self,listener,times,obstacles=(),geometry=None,surfaces=()):
        t=np.asarray(times,dtype=float)
        sound=np.zeros_like(t)
        for e in self.events:
            dist=max(.05,float(np.linalg.norm(e.source-np.asarray(listener))))
            travel=dist/self.speed
            elapsed=t-e.emit_time-travel
            valid=(elapsed>=0)&(elapsed<e.duration_s)
            amp=e.amplitude_pa_m/dist*np.exp(-self.absorption_per_m*dist)
            amp*=self.occlusion(e.source,listener,obstacles,geometry=geometry,surfaces=surfaces)
            sound+=np.where(valid,amp*np.sin(2*np.pi*e.frequency_hz*elapsed),0.)
        return sound
    def gc(self,sim_time):
        self.events=[e for e in self.events if sim_time<=e.emit_time+e.duration_s+10000/self.speed]
