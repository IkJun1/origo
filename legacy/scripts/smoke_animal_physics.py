#!/usr/bin/env python3
"""Real CPU force-driven animal-body and organism state coupling."""
import json
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator

world=World(87);world.enable_terrain(amplitude_m=.2)
sim=CoupledSimulator(world)
sim.register_physical_animal('horse',species='horse',position=(66,66),stored_energy_j=1e6)
sim.set_physical_animal_goal('horse',(70,66))
body=world.mechanics.bodies['animal:horse']
start=body.position.copy()
for _ in range(180):sim.step(.02)
motor=sim.physical_animals['horse']
assert body.position[0]>start[0]+.1
assert world.animals['horse'].position.tolist()==body.position.tolist()
assert motor.organism.stored_energy_j<1e6
restored=CoupledSimulator.from_dict(sim.to_dict())
assert restored.world.animals['horse'].position.tolist()==world.animals['horse'].position.tolist()
print(json.dumps(dict(start=start.tolist(),final=body.position.tolist(),
                      remaining_energy_j=motor.organism.stored_energy_j,
                      traction_work_j=motor.total_traction_work_j,
                      action=world.animals['horse'].action,pass_status=True),indent=2))
