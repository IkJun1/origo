#!/usr/bin/env python3
"""Fast sphere cannot cross a thin fixed sphere without a TOI collision."""
import json
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.connections.coupling import CoupledSimulator

w=World(78,mechanics='cpu');w.mechanics.gravity[:]=0.   # ballistic CCD is a CPU-only path
w.mechanics.ground_z=-100.
w.add_body(Body('fast',(64,64,2),velocity=(100,0,0),radius=.1))
w.add_body(Body('wall',(65,64,2),radius=.1,static=True))
sim=CoupledSimulator(w)
saved=sim.to_dict()
new=sim.transactional_step(.02,ballistic_ccd=True)
assert sim.to_dict()==saved
assert new.diagnostics.mechanics_contacts>=1
assert new.world.mechanics.bodies['fast'].position[0]<65.
assert new.world.mechanics.bodies['fast'].velocity[0]<0.
print(json.dumps(dict(time_s=new.world.time,
                      impact_count=new.diagnostics.mechanics_contacts,
                      postimpact_velocity_x_m_s=float(new.world.mechanics.bodies['fast'].velocity[0]),
                      passed=True),indent=2))
