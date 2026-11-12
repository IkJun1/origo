#!/usr/bin/env python3
"""Actual 2D conservative soil saturation transport with closed water owners."""
import json
import numpy as np
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator

w=World(15);w.enable_terrain(amplitude_m=.2)
sim=CoupledSimulator(w)
sim.register_terrain_water((60,60),(12,12),1.,initial_depth_m=.01)
soil=sim.register_terrain_soil(depth_m=.8,porosity=.3,saturation=.1,
                               hydraulic_diffusivity_m2_s=.2)
soil.water_m3[5,5]=soil.capacity_m3[5,5]
baseline=soil.total_water_m3(sim.water)
for _ in range(160):sim.step(.1)
assert abs(soil.total_water_m3(sim.water)-baseline)<1e-10
assert np.any(soil.water_m3[4:7,4:7]!=soil.water_m3[5,5])
print(json.dumps(dict(water_balance_error_m3=soil.total_water_m3(sim.water)-baseline,
                      soil_diffusion_substeps=sim.diagnostics.soil_diffusion_substeps,
                      local_saturation_center=float(soil.capacity_fraction[5,5]),
                      local_saturation_neighbor=float(soil.capacity_fraction[5,6]),
                      passed=True),indent=2))
