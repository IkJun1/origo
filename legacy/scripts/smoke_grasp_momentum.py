#!/usr/bin/env python3
"""3D torque audit for a genuinely central two-body spring-dashpot."""
import json
import numpy as np
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body

w=World(8);w.mechanics.gravity[:]=0;w.mechanics.ground_z=-100
a=w.add_body(Body('a',(64,64,3),radius=.2,mass=10.))
b=w.add_body(Body('b',(64,64.38,3),radius=.15,mass=2.))
w.attach_grasp('a','b',actor_anchor_local=(0,.2,0),
               target_anchor_local=(0,-.15,0),stiffness_n_m=100.,
               damping_n_s_m=30.,maximum_force_n=300.,
               release_force_n=500.)
b.velocity[0]=.4
initial=w.mechanics.angular_momentum().copy()
for _ in range(160):w.step_mechanics(.001,substeps=4)
error=float(np.linalg.norm(initial-w.mechanics.angular_momentum()))
assert error<5e-7
print(json.dumps(dict(angular_momentum_residual_kg_m2_s=error,
                      stored_spring_energy_j=w.mechanics.grasp_potential_energy(),
                      passed=True),indent=2))
