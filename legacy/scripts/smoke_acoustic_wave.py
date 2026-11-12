#!/usr/bin/env python3
"""3D reflection and propagation of finite-volume sound pressure."""
import json
import numpy as np
from systema.a_acoustics.acoustic_wave import AcousticWaveField3D
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator

field=AcousticWaveField3D.still((16,16,16),.5)
field.add_pressure_pulse((8,8,8),2.)
sim=CoupledSimulator(World())
sim.register_acoustic_wavefield('air',field)
initial=field.energy_j
for i in range(120):
    sim.step(.15*field.dx/(np.sqrt(3)*field.speed))
error=field.energy_j/initial-1.
assert abs(error)<.012
assert np.any(field.p)
restored=CoupledSimulator.from_dict(sim.to_dict())
assert restored.acoustic_wavefields['air'].steps==120
print(json.dumps(dict(simulated_time_s=sim.world.time,
                      relative_energy_error=error,
                      acoustic_field_energy_j=field.energy_j,
                      max_pressure_pa=float(np.max(np.abs(field.p))),
                      passed=True),indent=2))
