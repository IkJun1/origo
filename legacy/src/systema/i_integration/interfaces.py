"""B/C boundary: action on forces, sensory outputs without semantic truth labels."""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from systema.o_optics.optics import Camera
from systema.w_world.world import World
from systema.k_mechanics.voxel_contacts import rotation_matrix, exposed_voxel_surface_point

@dataclass
class SensoryFrame:
    time_s:float
    rgb:np.ndarray # raw uint8 camera data
    audio_pressure_pa:np.ndarray
    contact_impulses_ns:np.ndarray
    body_temperature_k:float|None
    gyro_rad_s_local:np.ndarray|None=None
    gravity_direction_local:np.ndarray|None=None
    grip_load_n:float|None=None

class BodyPort:
    def __init__(self,world:World,body_id:str):
        if body_id not in world.mechanics.bodies:raise ValueError('unknown body')
        self.world=world;self.id=body_id
    def apply_force(self,force_xyz):
        b=self.world.mechanics.bodies[self.id]
        f=np.asarray(force_xyz,dtype=float)
        if f.shape!=(3,) or not np.isfinite(f).all():raise ValueError('invalid force vector')
        b.force+=f
    def command_gripper(self,command):
        """Sensor-safe abstract gripper: host chooses nearest actual surface.

        No target ID, world pose or object material is returned to System C.
        """
        from systema.i_integration.gripper import command_gripper
        return command_gripper(self.world,self.id,command)

    def apply_local_force(self,force_local_n,point_local_m=None):
        """Apply a body-frame actuator force with world torque transformation.

        Avoid giving an embodied agent a world-space control axis. The actor
        receives no absolute position; host computes orientation internally.
        """
        body=self.world.mechanics.bodies[self.id]
        if body.static:
            raise ValueError('static bodies cannot be driven by local motors')
        local=np.asarray(force_local_n,dtype=float)
        if local.shape!=(3,) or not np.isfinite(local).all():
            raise ValueError('invalid local body force')
        world_force=rotation_matrix(body.orientation)@local
        if point_local_m is None:
            self.apply_force(world_force)
        else:
            self.apply_surface_force(world_force,point_local_m)

    def apply_surface_force(self,force_xyz,point_local_m):
        """Apply actual rigid force/torque at an exposed surface contact point.

        Coordinates are in the body's local frame. Sphere boundaries are
        radius-limited; voxel bodies use *occupied exposed faces* instead
        of the enclosing broadphase sphere. This does not create a
        hand/actor reaction force or magically establish tool contact.
        """
        b=self.world.mechanics.bodies[self.id]
        if b.static:
            raise ValueError('immobile body cannot receive motor force')
        f=np.asarray(force_xyz,dtype=float)
        r=np.asarray(point_local_m,dtype=float)
        if (f.shape!=(3,) or r.shape!=(3,) or not np.isfinite(f).all()
            or not np.isfinite(r).all()):
            raise ValueError('invalid force or attachment point')
        if self.id in self.world.geometry:
            if not exposed_voxel_surface_point(self.world.geometry[self.id],r):
                raise ValueError('force point must be on an exposed occupied voxel face')
        else:
            radius=float(np.linalg.norm(r))
            if not .95*b.radius<=radius<=1.05*b.radius:
                raise ValueError('surface force must act at the physical rigid sphere boundary')
        point_world=b.position+rotation_matrix(b.orientation)@r
        b.apply_force_at_point(f,point_world)

    def local_proprioception(self):
        """Ideal local gyro and graviception; no global pose/ID ground truth."""
        body=self.world.mechanics.bodies[self.id]
        local_to_world=rotation_matrix(body.orientation)
        gyro=local_to_world.T@body.angular_velocity
        gravity=local_to_world.T@self.world.mechanics.gravity
        length=float(np.linalg.norm(gravity))
        direction=(gravity/length if length>1e-12 else np.zeros(3))
        return gyro.copy(),direction.copy()

    def produce_sound(self,frequency_hz,amplitude_pa_m,duration_s):
        if frequency_hz<=0 or duration_s<=0:raise ValueError('invalid sound parameters')
        self.world.emit(self.world.mechanics.bodies[self.id].position,frequency_hz,amplitude_pa_m,duration_s)
    def observe(self,camera:Camera,audio_duration=.05,audio_sample_rate=4000,
                *,include_proprioception=False):
        body=self.world.mechanics.bodies[self.id]
        # A camera physically *inside its own mount* must not render an
        # imaginary opaque image of the enclosing body. Other bodies and
        # voxel solids still occlude it according to the real World geometry.
        bodies=self.world.mechanics.bodies.values()
        if getattr(camera,'mount_body_id',None)==self.id:
            bodies=[b for b in bodies if b.id!=self.id]
        rgb=camera.render(bodies,self.world.mechanics.ground_z,
                          terrain=self.world.terrain,geometry=self.world.geometry,
                          surfaces=self.world.deformable_surfaces())
        times=self.world.time+np.arange(round(audio_duration*audio_sample_rate))/audio_sample_rate
        aud=self.world.acoustics.pressure_at(
            body.position,times,list(self.world.mechanics.bodies.values()),
            geometry=self.world.geometry,surfaces=self.world.deformable_surfaces())
        impulses=np.array([c.impulse for c in self.world.mechanics.last_contacts if c.a==self.id or c.b==self.id],dtype=float)
        # Don't return object ids, materials, geometry, true world state, or other hidden labels.
        proprio=(self.local_proprioception() if include_proprioception else (None,None))
        grip_load=(self.world.mechanics.grasp_load_n(self.id)
                   if include_proprioception else None)
        return SensoryFrame(self.world.time,rgb,aud,impulses,body.temperature,
                            *proprio,grip_load_n=grip_load)
