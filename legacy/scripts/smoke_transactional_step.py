#!/usr/bin/env python3
"""A candidate integration step must not corrupt an original simulation."""
import json
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.connections.transaction import TransactionFailure

world=World(5);world.enable_terrain(amplitude_m=0.3)
sim=CoupledSimulator(world)
sim.register_terrain_water((10,10),(8,8),2.,initial_depth_m=.03)
sim.register_terrain_soil()
sim.register_local_plants(4.)
sim.add_local_plant('plant','grain',(1,1),.1)
original=sim.to_dict()
candidate=sim.transactional_step(1.)
assert sim.to_dict()==original
assert candidate.world.time==1.
candidate.thermal_edges.append(('missing-a','missing-b',1.))
candidate_snapshot=candidate.to_dict()
try:
    candidate.transactional_step(1.)
except TransactionFailure as exc:
    assert exc.stage=='thermal_first'
    assert candidate.to_dict()==candidate_snapshot
    print(json.dumps(dict(success=True,committed_candidate_time_s=candidate.world.time,
                          original_time_s=sim.world.time,
                          rejected_stage=exc.stage,
                          trace_count=len(exc.trace)),indent=2))
else:
    raise AssertionError('candidate failed to detect a broken thermal link')
