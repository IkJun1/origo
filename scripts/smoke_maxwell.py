#!/usr/bin/env python3
"""Vacuum plane wave with a real physical lightspeed and discrete invariants."""
import json
import numpy as np
from systema.e_electromagnetism.maxwell import PeriodicMaxwell3D,LIGHT_SPEED
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator

f=PeriodicMaxwell3D.vacuum((32,8,8),dx_m=.5)
x=np.arange(32)*f.dx
f.E[1]=np.sin(2*np.pi*x/(32*f.dx))[:,None,None]
f.B[2]=f.E[1]/LIGHT_SPEED
e0=f.energy_j
sim=CoupledSimulator(World(55))
sim.register_maxwell('periodic_vacuum',f)
for _ in range(100):
    sim.step(2e-10)
assert abs(f.energy_j/e0-1.)<.001
assert f.max_divergence_e<1e-12
assert f.max_divergence_b<1e-19
loaded=CoupledSimulator.from_dict(sim.to_dict())
assert loaded.maxwell_fields['periodic_vacuum'].steps==100
print(json.dumps(dict(solver='periodic centered curl + leapfrog',
                      world_time_s=sim.world.time,
                      field_energy_j=f.energy_j,
                      relative_energy_error=f.energy_j/e0-1,
                      electric_divergence_max=f.max_divergence_e,
                      magnetic_divergence_max=f.max_divergence_b,
                      native_backend='numpy cpu',passed=True),indent=2))
