"""B/C boundary: action on forces, sensory outputs without semantic truth labels."""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from .optics import Camera
from .world import World

@dataclass
class SensoryFrame:
    time_s:float
    rgb:np.ndarray # raw uint8 camera data
    audio_pressure_pa:np.ndarray
    contact_impulses_ns:np.ndarray
    body_temperature_k:float|None

class BodyPort:
    def __init__(self,world:World,body_id:str):
        if body_id not in world.mechanics.bodies:raise ValueError('unknown body')
        self.world=world;self.id=body_id
    def apply_force(self,force_xyz):
        b=self.world.mechanics.bodies[self.id]
        f=np.asarray(force_xyz,dtype=float)
        if f.shape!=(3,) or not np.isfinite(f).all():raise ValueError('invalid force vector')
        b.force+=f
    def produce_sound(self,frequency_hz,amplitude_pa_m,duration_s):
        if frequency_hz<=0 or duration_s<=0:raise ValueError('invalid sound parameters')
        self.world.emit(self.world.mechanics.bodies[self.id].position,frequency_hz,amplitude_pa_m,duration_s)
    def observe(self,camera:Camera,audio_duration=.05,audio_sample_rate=4000):
        body=self.world.mechanics.bodies[self.id]
        rgb=camera.render(self.world.mechanics.bodies.values(),self.world.mechanics.ground_z,
                          terrain=self.world.terrain,geometry=self.world.geometry)
        times=self.world.time+np.arange(round(audio_duration*audio_sample_rate))/audio_sample_rate
        aud=self.world.acoustics.pressure_at(
            body.position,times,list(self.world.mechanics.bodies.values()),
            geometry=self.world.geometry)
        impulses=np.array([c.impulse for c in self.world.mechanics.last_contacts if c.a==self.id or c.b==self.id],dtype=float)
        # Don't return object ids, materials, geometry, true world state, or other hidden labels.
        return SensoryFrame(self.world.time,rgb,aud,impulses,body.temperature)
