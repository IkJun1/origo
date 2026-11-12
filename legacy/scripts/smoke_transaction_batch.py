#!/usr/bin/env python3
"""Multi-step copy-on-write world survives shared finite carbon, snow, soil."""
import json
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.connections.transaction import closed_budgets

w=World(55);w.enable_terrain(amplitude_m=.2)
sim=CoupledSimulator(w)
sim.register_terrain_water((60,60),(6,6),2.,initial_depth_m=.05)
sim.register_terrain_soil(hydraulic_diffusivity_m2_s=.1)
sim.register_hydrologic_cycle(initial_atmospheric_water_m3=.5)
sim.register_snowpack(initial_swe_depth_m=.001)
sim.register_terrain_sediment(initial_bed_depth_m=.05,erosion_rate_m_s=.001)
initial=closed_budgets(sim)
saved=sim.to_dict()
next_world=sim.transactional_advance(2.,dt=.04)
assert sim.to_dict()==saved
assert abs(next_world.world.time-2.)<1e-12
for k,before in initial.items():
    assert abs(closed_budgets(next_world)[k]-before)<1e-9
print(json.dumps(dict(steps=next_world.diagnostics.steps,
                      time_s=next_world.world.time,
                      checked_budget_keys=sorted(initial),
                      stage_count=len(next_world.stage_trace()),
                      original_world_unchanged=True,passed=True),indent=2))
