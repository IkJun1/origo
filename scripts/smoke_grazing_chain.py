#!/usr/bin/env python3
"""One carbon-conserving food chain across physical animal + individual plants."""
import json
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator

w=World(50);w.enable_terrain(amplitude_m=.15)
sim=CoupledSimulator(w)
sim.register_terrain_water((60,60),(8,8),2.,initial_depth_m=.05)
sim.register_terrain_soil()
sim.register_local_plants(20.)
sim.add_local_plant('grass','grass',(2,2),2.)
sim.register_physical_animal('deer',species='deer',position=(65,65),
                             stored_energy_j=30000.)
sim.register_grazing_link('deer','grass',carbon_rate_kg_s=.002,reach_m=3.)
initial=sim.local_plants.total_carbon_kg
for _ in range(120):sim.step(.05)
end=sim.local_plants.total_carbon_kg
assert abs(initial-end)<1e-9
assert sim.diagnostics.dietary_carbon_grazed_kg>0.
assert sim.diagnostics.dietary_carbon_respired_kg>0.
print(json.dumps(dict(total_carbon_before_kg=initial,total_carbon_after_kg=end,
                      residual_kg=end-initial,consumed_plant_carbon_kg=sim.diagnostics.dietary_carbon_grazed_kg,
                      respired_carbon_kg=sim.diagnostics.dietary_carbon_respired_kg,
                      remaining_plant_carbon_kg=sim.local_plants.plants['grass'].carbon_kg,
                      animal_energy_j=sim.physical_animals['deer'].organism.stored_energy_j,
                      passed=True),indent=2))
