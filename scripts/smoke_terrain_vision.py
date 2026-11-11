#!/usr/bin/env python3
"""Same continuous World terrain is used by physics, hydrology and RGB camera."""
import json
import numpy as np
from systema.w_world.world import World
from systema.o_optics.optics import Camera
from systema.k_mechanics.mechanics import Body
from systema.i_integration.interfaces import BodyPort

world=World(18)
terrain=world.enable_terrain(cell_m=24.,amplitude_m=2.)
x,y=65.,67.
z=terrain.height(x,y)+1.2
world.add_body(Body('observer',[x,y,z],radius=.1))
camera=Camera((x,y-7.,z+.5),(x,y+6.,z-1.),width=32,height=24)
port=BodyPort(world,'observer')
frame=port.observe(camera,audio_duration=.002)
original=camera.render(world.mechanics.bodies.values(),ground_z=0.)
assert frame.rgb.shape==(24,32,3)
assert np.count_nonzero(frame.rgb!=original)>0
print(json.dumps(dict(pixel_count=frame.rgb.shape[0]*frame.rgb.shape[1],
                      terrain_height_at_observer_m=terrain.height(x,y),
                      changed_rgb_values=int(np.count_nonzero(frame.rgb!=original)),
                      passed=True),indent=2))
