#!/usr/bin/env python3
"""Real 3D opaque collider blocks direct sunlight, reduces plant carbon uptake."""
import json
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.k_mechanics.mechanics import Body

w=World(94);w.enable_terrain(amplitude_m=0.)
sim=CoupledSimulator(w)
sim.register_terrain_water((60,60),(8,8),2.,initial_depth_m=.1)
sim.register_terrain_soil()
sim.register_local_plants(10.)
sim.add_local_plant('shadowed','grass',(2,2),.5)
sim.add_local_plant('sunlit','grass',(4,2),.5)
sim.enable_plant_shadows((0,0,1),max_distance_m=8.,diffuse_fraction=.1)
z=w.terrain.height(65,65)
w.add_body(Body('obstacle',(65,65,z+2),radius=.5,material='wood',static=True))
factors=sim._plant_light_factors()
assert factors['shadowed']==.1 and factors['sunlit']==1.
baseline=sim.local_plants.total_carbon_kg
sim._water_step(200.)
assert sim.local_plants.plants['sunlit'].carbon_kg>sim.local_plants.plants['shadowed'].carbon_kg
assert abs(sim.local_plants.total_carbon_kg-baseline)<1e-11
print(json.dumps(dict(shadow_factor=factors['shadowed'],
                      direct_sun_factor=factors['sunlit'],
                      carbon_balance_error_kg=sim.local_plants.total_carbon_kg-baseline,
                      passed=True),indent=2))
