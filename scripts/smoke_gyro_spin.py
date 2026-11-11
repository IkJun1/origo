#!/usr/bin/env python3
"""Verify torque-free asymmetric 3D body conserves angular momentum."""
import json
import numpy as np
from systema.w_world.world import World
from systema.m_matter.geometry import VoxelSolid
from systema.k_mechanics.mechanics import Body

w=World(88);w.mechanics.gravity[:]=0;w.mechanics.ground_z=-100
b=w.add_body(Body('spin',(64,64,5.),material='wood'),
             VoxelSolid.block((.5,.3,.2),.1,'wood'))
b.angular_velocity[:]=[2.,3.,6.]
l0=w.mechanics.angular_momentum().copy()
energy=w.mechanics.kinetic_energy()
for _ in range(1000):w.step_mechanics(.0002)
error=float(np.linalg.norm(w.mechanics.angular_momentum()-l0))
relative=error/float(np.linalg.norm(l0))
drift=abs(w.mechanics.kinetic_energy()-energy)/energy
assert relative<.002 and drift<.002
print(json.dumps(dict(relative_angular_momentum_error=relative,
                      relative_free_spin_energy_error=drift,passed=True),indent=2))
