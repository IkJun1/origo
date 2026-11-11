#!/usr/bin/env python3
"""External physical actuation has independently measured energy input."""
import json
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body

w=World(7)
w.mechanics.ground_z=-100
w.mechanics.gravity[:]=0
w.add_body(Body('actor',(64,64,5),radius=.2,mass=10))
b=w.add_body(Body('workpiece',(64,64.38,5),radius=.15,mass=2))
w.attach_grasp('actor','workpiece',
    actor_anchor_local=(0,.2,0),
    target_anchor_local=(0,-.15,0),stiffness_n_m=100.,
    damping_n_s_m=15.,maximum_force_n=500.,release_force_n=800.)
b.velocity[1]=.2
m=w.mechanics
initial=m.kinetic_energy()+m.grasp_potential_energy()
for _ in range(500):
    m.bodies['actor'].force[:]=[0,25,0]
    w.step_mechanics(.0002,substeps=2)
final=m.kinetic_energy()+m.grasp_potential_energy()+m.grasp_damping_heat_j
relative=abs(final-initial-m.external_load_work_j)/m.external_load_work_j
assert relative<.02
print(json.dumps(dict(numerical_work_j=m.external_load_work_j,
                      stored_damping_j=m.grasp_damping_heat_j,
                      mechanical_energy_closure_relative_error=relative,
                      passed=True),indent=2))
