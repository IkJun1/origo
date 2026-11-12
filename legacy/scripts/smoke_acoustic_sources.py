#!/usr/bin/env python3
"""Actual World.emit mapped to a 3D pressure impulse and source energy."""
import json
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.a_acoustics.acoustic_wave import AcousticWaveField3D

world=World()
sim=CoupledSimulator(world)
f=sim.register_acoustic_wavefield('sound',AcousticWaveField3D.still((12,12,12),.5))
link=sim.link_world_audio_to_wavefield('sound',(60.,60.,0.),
                                        gain_pa_per_pa_m=.8)
world.emit((62.,62.,2.),420.,2.,.2)
initial=f.energy_j
sim.step(.0001)
assert f.energy_j>initial
assert link.deposited_events==1
s=sim.to_dict()
restored=CoupledSimulator.from_dict(s)
restored.step(.0001)
assert restored.acoustic_source_links['sound'].deposited_events==1
print(json.dumps(dict(injected_events=link.deposited_events,
                      source_energy_j=link.source_energy_j,
                      wave_energy_j=f.energy_j,
                      restored_cursor=restored.acoustic_source_links['sound'].event_cursor,
                      passed=True),indent=2))
