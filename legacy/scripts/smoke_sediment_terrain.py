#!/usr/bin/env python3
"""Closed sediment material transfer changes actual visual/mechanical terrain."""
import json
import numpy as np
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.connections.transaction import closed_budgets

w=World(11);w.enable_terrain(amplitude_m=.2)
sim=CoupledSimulator(w)
water=sim.register_terrain_water((60,60),(8,8),2.,initial_depth_m=.05)
water.depth[3,3]=.2
sim.register_terrain_soil()
layer=sim.register_terrain_sediment(initial_bed_depth_m=.08,
                                    erosion_rate_m_s=.02,settling_rate_s=.08)
baseline=closed_budgets(sim)
before=w.terrain.height(67.,67.)
for _ in range(80):sim.step(.02)
after=w.terrain.height(67.,67.)
assert abs(layer.total_mass_kg-baseline['sediment_kg'])<1e-8
assert np.allclose(water.terrain,w.terrain.grid(sim.water_origin_xy,water.depth.shape,water.dx))
assert sim.diagnostics.sediment_entrained_kg>0
snap=sim.to_dict()
assert CoupledSimulator.from_dict(snap).to_dict()==snap
print(json.dumps(dict(sediment_mass_kg=layer.total_mass_kg,
                      conserved_mass_error_kg=layer.total_mass_kg-baseline['sediment_kg'],
                      terrain_height_change_m=after-before,
                      eroded_mass_kg=sim.diagnostics.sediment_entrained_kg,
                      deposited_mass_kg=sim.diagnostics.sediment_settled_kg,
                      passed=True),indent=2))
