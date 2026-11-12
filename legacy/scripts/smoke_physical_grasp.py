#!/usr/bin/env python3
"""Actual near-contact anchored spring in force-pair CPU physics."""
import json
import numpy as np
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.connections.coupling import CoupledSimulator

w=World(8)
w.mechanics.gravity[:]=0
w.mechanics.ground_z=-100
actor=w.add_body(Body('actor',(64.,64.,4.),mass=25.,radius=.3))
tool=w.add_body(Body('tool',(64.,64.48,4.),mass=3.,radius=.18))
w.attach_grasp('actor','tool',
    actor_anchor_local=(0.,.3,0.),
    target_anchor_local=(0.,-.18,0.))
sim=CoupledSimulator(w)
tool.velocity[1]=.4
before=w.mechanics.momentum()
for _ in range(40):sim.step(.005)
after=w.mechanics.momentum()
assert np.allclose(before,after,atol=1e-8)
assert len(w.mechanics.grasps)==1
snapshot=sim.to_dict()
restored=CoupledSimulator.from_dict(snapshot)
assert restored.to_dict()==snapshot
print(json.dumps(dict(momentum_error_kg_m_s=float(np.linalg.norm(after-before)),
                      anchor_count=len(w.mechanics.grasps),
                      recovered_anchor_count=len(restored.world.mechanics.grasps),
                      passed=True),indent=2))
