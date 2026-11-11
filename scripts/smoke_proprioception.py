#!/usr/bin/env python3
"""Actually apply off-center force and serialize body-relative sensory signals."""
import json
import numpy as np
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.o_optics.optics import Camera
from systema.i_integration.interfaces import BodyPort
from systema.i_integration.agent_boundary import encode_frame, apply_action

w=World(9);w.mechanics.ground_z=-100.
body=w.add_body(Body('embodied',(64.,64.,3.),radius=.4))
port=BodyPort(w,'embodied')
action=dict(protocol=2,kind='action',force_n=[0,8,0],
            force_point_local_m=[.4,0,0],sound=None)
apply_action(port,action)
torque=body.torque.copy()
assert torque[2]>0
w.step_mechanics(.02,substeps=2)
frame=port.observe(Camera((64,62,3),(64,64,3),width=8,height=6),
                   audio_duration=.001,include_proprioception=True)
msg=encode_frame(frame)
assert len(msg['gyro_rad_s_local'])==3
assert len(msg['gravity_direction_local'])==3
assert 'world_position' not in msg
print(json.dumps(dict(torque_z_nm=float(torque[2]),
                      angular_velocity_z_rad_s=float(body.angular_velocity[2]),
                      gyro_local=msg['gyro_rad_s_local'],
                      gravity_direction_local=msg['gravity_direction_local'],
                      passed=True),indent=2))
