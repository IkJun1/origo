#!/usr/bin/env python3
"""Check limited passive grasp energy accounting in a zero-external-work cell."""
import json
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body

w=World(3)
w.mechanics.ground_z=-100
w.mechanics.gravity[:]=0
w.add_body(Body('a',(64,64,4),radius=.2,mass=10.))
b=w.add_body(Body('b',(64,64.4,4),radius=.15,mass=2.))
w.attach_grasp('a','b',actor_anchor_local=(0,.2,0),
               target_anchor_local=(0,-.15,0),
               stiffness_n_m=100.,damping_n_s_m=15.,
               maximum_force_n=300.,release_force_n=500.,
               initial_gap_m=.1)
b.velocity[1]=.25
m=w.mechanics
start=m.kinetic_energy()+m.grasp_potential_energy()
for _ in range(400):w.step_mechanics(.00025,substeps=2)
finish=m.kinetic_energy()+m.grasp_potential_energy()+m.grasp_damping_heat_j
error=abs(finish-start)/start
assert m.grasp_damping_heat_j>0 and error<.015
print(json.dumps(dict(stored_damping_energy_j=m.grasp_damping_heat_j,
                      relative_energy_closure_error=error,passed=True),indent=2))
