#!/usr/bin/env python3
"""Cross-batch conservative terrain water -> soil -> individual plants."""
import json
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator

world=World(74)
world.enable_terrain(cell_m=32.,amplitude_m=1.5)
sim=CoupledSimulator(world)
sim.register_terrain_water((60.,60.),(12,12),2.,initial_depth_m=.06)
sim.register_terrain_soil(depth_m=.75,porosity=.35,saturation=.2,
                          infiltration_m_s=.00001)
sim.register_local_plants(atmospheric_carbon_kg=10.)
sim.add_local_plant('oak_01','tree',(3,3),1.)
before=dict(water_m3=sim.soil_water.total_water_m3(sim.water),
            carbon_kg=sim.local_plants.total_carbon_kg)
for _ in range(80):
    sim.step(60.)
after=dict(water_m3=sim.soil_water.total_water_m3(sim.water),
           carbon_kg=sim.local_plants.total_carbon_kg)
assert abs(before['water_m3']-after['water_m3'])<1e-9
assert abs(before['carbon_kg']-after['carbon_kg'])<1e-10
print(json.dumps(dict(before=before,after=after,
                      plant_count=len(sim.local_plants.plants),
                      infiltration_m3=sim.diagnostics.soil_infiltrated_m3,
                      transpiration_m3=sim.diagnostics.plant_water_transpired_m3,
                      carbon_assimilation_kg=sim.diagnostics.plant_carbon_assimilated_kg),
                 indent=2))
