#!/usr/bin/env python3
"""Verify GLB ground matches the same terrain used by World mechanics."""
from pathlib import Path
import tempfile
import json
import numpy as np
import trimesh
from systema.w_world.world import World
from systema.i_integration.visualize import export_glb

w=World(28)
w.enable_terrain(cell_m=14.,amplitude_m=1.5)
with tempfile.TemporaryDirectory() as root:
    path=Path(root)/'world.glb'
    export_glb(w,path,focus=(64,64),radius=10,
               include_region_vegetation=False,terrain_resolution_m=2.)
    scene=trimesh.load(path,force='scene')
    pose,name=scene.graph['terrain']
    vert=trimesh.transform_points(scene.geometry[name].vertices,pose)
    residual=max(abs(z-w.terrain.height(x,y)) for x,y,z in vert)
    assert residual<1e-4
    assert np.ptp(vert[:,2])>.01
    print(json.dumps(dict(vertices=len(vert),z_span_m=float(np.ptp(vert[:,2])),
                          max_height_error_m=float(residual),passed=True),indent=2))
