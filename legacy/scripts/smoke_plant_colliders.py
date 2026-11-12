#!/usr/bin/env python3
"""A live plant's explicit carbon inventory drives its fixed 3D collision voxels."""
import json
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.g_ecology.plant_colliders import DRY_BIOMASS_CARBON_FRACTION

w=World(25);w.enable_terrain(amplitude_m=.2)
sim=CoupledSimulator(w)
sim.register_terrain_water((60,60),(8,8),2.,initial_depth_m=.1)
sim.register_terrain_soil()
sim.register_local_plants(20.)
sim.add_local_plant('young_oak','tree',(2,2),2.)
sim.bind_plant_collider('young_oak',pitch_m=.1)
initial_carbon=sim.local_plants.total_carbon_kg
for _ in range(120):sim.step(.5)
plant=sim.local_plants.plants['young_oak']
body=sim.world.mechanics.bodies['plant:young_oak']
assert abs(body.mass-plant.carbon_kg/DRY_BIOMASS_CARBON_FRACTION)<1e-10
assert abs(sim.local_plants.total_carbon_kg-initial_carbon)<1e-10
reloaded=CoupledSimulator.from_dict(sim.to_dict())
assert reloaded.plant_colliders['young_oak'].body_id=='plant:young_oak'
print(json.dumps(dict(carbon_kg=plant.carbon_kg,collision_dry_mass_kg=body.mass,
                      living_shape_voxels=sim.world.geometry[body.id].occupied,
                      finite_carbon_budget_kg=initial_carbon,
                      passed=True),indent=2))
