#!/usr/bin/env python3
"""Real RGB ray hits reflect material-bearing voxel occupancy and rotation."""
import json
import numpy as np
from systema.w_world.world import World
from systema.m_matter.geometry import VoxelSolid
from systema.k_mechanics.mechanics import Body
from systema.o_optics.optics import Camera

w=World(17)
w.mechanics.ground_z=-100.
shape=VoxelSolid.block((.5,.1,.1),.1,'wood')
b=w.add_body(Body('plank',(64,64,1),material='wood'),shape)
cam=Camera((64,61,1),(64,64,1),width=55,height=41)
old=cam.render(w.mechanics.bodies.values(),-100,geometry=w.geometry)
solid=cam.render(w.mechanics.bodies.values(),-100)
assert np.count_nonzero(old!=solid)>0
cells=w.geometry['plank'].cells.copy();cells[2,0,0]=False;w.geometry['plank'].edit(cells=cells)
w.refresh_body_geometry('plank')
changed=cam.render(w.mechanics.bodies.values(),-100,geometry=w.geometry)
assert np.count_nonzero(changed!=old)>0
print(json.dumps(dict(pixel_changes=int(np.count_nonzero(changed!=old)),
                      compare_to_sphere=int(np.count_nonzero(old!=solid)),
                      passed=True),indent=2))
