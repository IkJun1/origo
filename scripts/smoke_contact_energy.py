#!/usr/bin/env python3
"""Isolated rigid contact pre/post kinetic loss measurement."""
import json
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body

w=World(3)
w.mechanics.gravity[:]=0
w.mechanics.ground_z=0
w.add_body(Body('impact',(64,64,.105),radius=.1,mass=2.,
                velocity=(0,0,-3.)))
before=w.mechanics.kinetic_energy()
w.step_mechanics(.01)
m=w.mechanics
residual=m.kinetic_energy()+m.contact_dissipation_j-m.contact_numerical_gain_j-before
assert m.contact_dissipation_j>0 and abs(residual)<1e-10
print(json.dumps(dict(kinetic_energy_loss_j=m.contact_dissipation_j,
                      unresolved_gain_j=m.contact_numerical_gain_j,
                      energy_residual_j=residual,passed=True),indent=2))
