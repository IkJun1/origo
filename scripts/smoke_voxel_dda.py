#!/usr/bin/env python3
"""Large occupied voxel solid uses 3D grid traversal without fake sphere."""
import json
import numpy as np
from systema.m_matter.geometry import VoxelSolid
from systema.k_mechanics.mechanics import Body
from systema.o_optics.voxel_vision import cast_voxel_rays

solid=VoxelSolid.block((15,15,.1),.1,'wood')
body=Body('large',(0,0,1),material='wood',radius=20.)
rays=np.array([[0.,1.,0.],[0.,-1.,0.]])
depth,normals,colors=cast_voxel_rays((0,-20,1),rays,body,solid)
assert abs(depth[0]-12.5)<1e-7
assert not np.isfinite(depth[1])
print(json.dumps(dict(occupied_cells=solid.occupied,
                      first_hit_m=float(depth[0]),
                      first_hit_material_rgb=colors[0].tolist(),
                      fake_sphere_hit=False,passed=True),indent=2))
