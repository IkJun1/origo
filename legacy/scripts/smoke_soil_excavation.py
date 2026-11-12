#!/usr/bin/env python3
"""Tool work cuts actual finite terrain, whose material reappears as debris."""
import json
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator

w=World(7);w.enable_terrain(amplitude_m=.3)
sim=CoupledSimulator(w)
sim.register_terrain_water((60,60),(8,8),2.,initial_depth_m=.1)
sim.register_terrain_soil()
sim.register_terrain_sediment(initial_bed_depth_m=.2,erosion_rate_m_s=0.)
initial=sim.mobile_soil_and_debris_mass_kg()
x,y=65.,65.
old=w.terrain.height(x,y)
removed=sim.excavate_soil((x,y),1.6,work_j=2e8)
dug=w.terrain.height(x,y)
assert removed>0 and dug<old
sim.place_soil_debris((2,2),removed)
assert abs(sim.mobile_soil_and_debris_mass_kg()-initial)<1e-9
assert abs(w.terrain.height(x,y)-old)<1e-12
print(json.dumps(dict(excavated_mass_kg=removed,
                      terrain_drop_m=old-dug,
                      restored_height_m=w.terrain.height(x,y),
                      soil_mass_residual_kg=sim.mobile_soil_and_debris_mass_kg()-initial,
                      passed=True),indent=2))
