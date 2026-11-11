#!/usr/bin/env python3
"""Region/day weather drives individual plant and finite hydrology owners."""
import json
from systema.w_world.world import World,DAY
from systema.connections.coupling import CoupledSimulator

world=World(21);world.enable_terrain(amplitude_m=.5)
sim=CoupledSimulator(world)
sim.register_terrain_water((60.,60.),(8,8),2.,initial_depth_m=.03)
sim.register_terrain_soil()
sim.register_hydrologic_cycle(initial_atmospheric_water_m3=.5)
sim.register_local_plants(10.)
sim.add_local_plant('grass','grass',(2,2),.3)
sim.bind_regional_climate(0,0)
initial=sim.soil_water.total_water_m3(sim.water)
for _ in range(100):sim.step(.1)
later=sim.regional_climate.sample(world.seed,DAY*100)
assert abs(sim.soil_water.total_water_m3(sim.water)-initial)<1e-10
assert sim.local_insolation>0
print(json.dumps(dict(world_time_s=world.time,
                      current_temperature_k=sim.ambient_k,
                      daily_insolation=sim.local_insolation,
                      daily_rain_rate_m_s=sim.hydrologic_cycle.rainfall_rate_m_s,
                      water_budget_error_m3=sim.soil_water.total_water_m3(sim.water)-initial,
                      forecast_day100_temperature_k=later['ambient_k'],passed=True),indent=2))
