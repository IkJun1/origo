"""Host-owned body-relative camera for System B/C sensory observation.

The camera pose is computed from the controlled physical body's 6-DoF
transform. Only the rendered RGB and local sensors cross the agent boundary.
"""
from __future__ import annotations
import numpy as np
from systema.o_optics.optics import Camera
from systema.k_mechanics.voxel_contacts import rotation_matrix


def mounted_camera(world,body_id,*,offset_local_m=(0.,0.,.13),
                   forward_local=(0.,1.,-.18),width=48,height=32,fov=70.):
    """Build one camera rigidly attached to a physical body at this instant."""
    if body_id not in world.mechanics.bodies:
        raise ValueError('camera mount body does not exist')
    body=world.mechanics.bodies[body_id]
    offset=np.asarray(offset_local_m,dtype=float)
    forward=np.asarray(forward_local,dtype=float)
    if (offset.shape!=(3,) or forward.shape!=(3,)
        or not np.isfinite(offset).all() or not np.isfinite(forward).all()
        or np.linalg.norm(forward)<1e-8):
        raise ValueError('invalid body-relative sensor transform')
    orientation=rotation_matrix(body.orientation)
    camera_position=body.position+orientation@offset
    target=camera_position+orientation@(forward/np.linalg.norm(forward))
    camera=Camera(camera_position,target,width=width,height=height,fov=fov)
    camera.mount_body_id=body_id  # host-only marker; absent from SensoryFrame
    return camera
