#!/usr/bin/env python3
"""Conserved finite precipitation/infiltration/evaporation/transpiration demo."""
import json
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator

w=World(42);w.enable_terrain(amplitude_m=.5)
sim=CoupledSimulator(w)
sim.register_terrain_water((64,64),(8,8),1.,initial_depth_m=.01)
sim.register_terrain_soil()
sim.register_hydrologic_cycle(rainfall_rate_m_s=1e-4,
                              evaporation_rate_m_s=1e-5,
                              initial_atmospheric_water_m3=.2)
sim.register_local_plants(5.)
sim.add_local_plant('tree','tree',(3,3),.5)
start=sim.soil_water.total_water_m3(sim.water)
for _ in range(50):sim.step(1.)
end=sim.soil_water.total_water_m3(sim.water)
assert abs(start-end)<1e-9
print(json.dumps(dict(start_water_m3=start,end_water_m3=end,
                      residual_m3=end-start,precipitated_m3=sim.diagnostics.atmosphere_rain_m3,
                      evaporated_m3=sim.diagnostics.surface_evaporation_m3,
                      infiltrated_m3=sim.diagnostics.soil_infiltrated_m3,
                      transpired_m3=sim.diagnostics.plant_water_transpired_m3),
                 indent=2))
