#!/usr/bin/env python3
"""One opaque voxel stem blocks acoustic rays only where occupied."""
import json
from systema.a_acoustics.acoustics import Acoustics
from systema.m_matter.geometry import VoxelSolid
from systema.k_mechanics.mechanics import Body

a=Acoustics()
b=Body('stem',(.35,0,1),radius=.8,material='wood')
solid=VoxelSolid.block((.1,.1,1.),.1,'wood')
src=(0.,-3.,1.)
dst=(0.,3.,1.)
sphere=a.occlusion(src,dst,[b])
voxel=a.occlusion(src,dst,[b],geometry={'stem':solid})
b.position[0]=0.
true_block=a.occlusion(src,dst,[b],geometry={'stem':solid})
assert sphere==.3 and voxel==1. and true_block==.3
print(json.dumps(dict(false_sphere_attenuation=sphere,
                      clear_voxel_path_attenuation=voxel,
                      voxel_occupied_path_attenuation=true_block,
                      passed=True),indent=2))
