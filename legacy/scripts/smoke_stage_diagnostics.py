#!/usr/bin/env python3
"""Operator-level diagnostic trace under an injected, reproducible failure."""
import json
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.connections.stage_diagnostics import CouplingStageError

sim=CoupledSimulator(World())
sim.enable_stage_trace(max_entries=32,capture_replay=True)
sim.step(.01)
assert sim.stage_trace()[-1]['stage']=='contact_wear'
sim._water_step=lambda dt: (_ for _ in ()).throw(ValueError('simulated water integration error'))
try:
    sim.step(.01)
except CouplingStageError as exc:
    assert exc.stage=='water_soil_plants'
    print(json.dumps(dict(detected_stage=exc.stage,original_error=str(exc.original_error),
                          records=len(sim.stage_trace()),pre_step_time_s=sim._stage_last_replay['world']['time'],
                          successful=True),indent=2))
else:
    raise AssertionError('diagnostic stage did not capture the injected failure')
