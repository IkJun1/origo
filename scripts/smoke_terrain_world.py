#!/usr/bin/env python3
"""Cross-batch CPU terrain, material voxel contact and hydrology smoke."""
import json
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.m_matter.geometry import VoxelSolid
from systema.connections.coupling import CoupledSimulator

w=World(seed=42)
t=w.enable_terrain(cell_m=32.,amplitude_m=2.)
x,y=64.,64.
body=w.add_body(Body('wood',position=[x,y,t.height(x,y)+.7],material='wood'),
                VoxelSolid.block((.2,.2,.2),.1,'wood'))
sim=CoupledSimulator(w)
water=sim.register_terrain_water((56.,56.),(16,16),1.,initial_depth_m=.01)
initial_volume=water.volume_m3
for _ in range(90):
    sim.step(.005)
out=dict(terrain_height_m=t.height(x,y),body_height_m=float(body.position[2]),
         water_volume_m3=water.volume_m3,water_volume_delta_m3=water.volume_m3-initial_volume,
         world_time_s=w.time,region_terrain_m=w.get_region(0,0).terrain_mean)
assert abs(out['water_volume_delta_m3'])<1e-8
assert out['body_height_m']>t.height(x,y)-.1
print(json.dumps(out,indent=2))
