#!/usr/bin/env python3
"""Actual PyChrono copy-on-write coupled steps on terrain; candidates continue the shared engine."""
import json
import numpy as np
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.connections.coupling import CoupledSimulator

world=World(29)
terrain=world.enable_terrain(cell_m=32.,amplitude_m=.4)
x,y=64.3,64.4
z=terrain.height(x,y)+1.
body=world.add_body(Body('ball',[x,y,z],radius=.15,mass=1.))
world.use_native_mechanics('chrono')
sim=CoupledSimulator(world)
before=sim.to_dict()
old_step_count=world._native_runtime.step_count
candidate=sim.transactional_step(.02,mechanics_substeps=2,
                                  native_contact_mode='observe_only')
assert sim.to_dict()==before, 'original native-backed simulation was modified'
assert candidate.world._native_runtime is world._native_runtime   # the engine continues (sleep, contacts)
assert world._native_runtime.step_count==old_step_count+1
assert candidate.world.mechanics_backend=='chrono'
assert candidate.world.time==.02
assert candidate.world.mechanics.bodies['ball'].position[2]<body.position[2]
new=candidate.transactional_step(.02,native_contact_mode='observe_only')
assert new.world.time==.04
assert candidate.world.time==.02
assert np.isfinite(new.world.mechanics.bodies['ball'].position).all()
print(json.dumps(dict(success=True,backend='installed PyChrono',
                      old_step_count=old_step_count,
                      new_step_count=new.world._native_runtime.step_count,
                      original_height=float(body.position[2]),
                      candidate_height=float(candidate.world.mechanics.bodies['ball'].position[2]),
                      second_candidate_height=float(new.world.mechanics.bodies['ball'].position[2]),
                      caveat='Candidate shares the Chrono runtime; stepping a discarded original rebuilds it'),indent=2))
