#!/usr/bin/env python3
"""Winter snowfall and spring thaw use finite water ownership and real terrain."""
import json
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.connections.transaction import closed_budgets

w=World(26);w.enable_terrain(amplitude_m=.3)
sim=CoupledSimulator(w)
sim.register_terrain_water((60,60),(6,6),2.,initial_depth_m=.03)
sim.register_terrain_soil()
sim.register_hydrologic_cycle(rainfall_rate_m_s=.002,
                              initial_atmospheric_water_m3=2.)
snow=sim.register_snowpack(melt_rate_m_s_k=.001)
initial=closed_budgets(sim)['water_m3']
sim.ambient_k=263.
for _ in range(5):sim.step(.2)
after_snow=snow.total_water_m3
assert after_snow>0
winter_material=w.terrain.sample(65.,65.).material
sim.hydrologic_cycle.rainfall_rate_m_s=0.
sim.ambient_k=288.
for _ in range(10):sim.step(.2)
assert snow.total_water_m3<after_snow
assert abs(closed_budgets(sim)['water_m3']-initial)<1e-10
print(json.dumps(dict(snowfall_water_m3=after_snow,
                      snow_after_thaw_m3=snow.total_water_m3,
                      winter_ground_material=winter_material,
                      total_water_residual_m3=closed_budgets(sim)['water_m3']-initial,
                      passed=True),indent=2))
