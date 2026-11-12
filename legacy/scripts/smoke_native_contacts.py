#!/usr/bin/env python3
"""REAL installed PyChrono 10.x contact callback and coupled observe-only smoke."""
import json
import math
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.connections.coupling import CoupledSimulator
from systema.vec import v3


def main():
    world=World();world.mechanics.ground_z=0.
    b=world.add_body(Body('contact_probe',v3(3.,3.,.35),radius=.1,mass=1.,material='wood'))
    world.use_native_mechanics('chrono')
    backend=world._native_runtime.backend
    if not backend.contact_reporting_available:
        raise RuntimeError('installed PyChrono lacks callable ReportAllContacts binding')
    observed=[]
    for _ in range(160):
        world.step_mechanics(.01)
        observed.extend(world.native_contact_observations())
        if len(observed)>=4:
            break
    if not observed:
        raise AssertionError('no native contact callbacks for sphere/ground impact')
    assert all(v.body_a in (None,'contact_probe') and v.body_b in (None,'contact_probe') for v in observed)
    assert all(v.body_a != v.body_b for v in observed)
    assert all(v.has_calibrated_impulse is False for v in observed)
    assert all(abs(math.sqrt(sum(q*q for q in v.normal_a_to_b))-1.)<1e-5 for v in observed)
    assert b.position[2] > -.2 and all(math.isfinite(x) for x in b.position)
    sim=CoupledSimulator(world)
    before_events=len(world.acoustics.events)
    sim.step(.01,native_contact_mode='observe_only')
    assert sim.diagnostics.steps==1
    assert sim.diagnostics.eroded_mass_kg==0
    assert len(world.acoustics.events)==before_events
    print(json.dumps(dict(backend='pychrono',actual_native_contact_callback=True,
          samples=len(observed),latest_step_samples=len(world.native_contact_observations()),
          latest_sample=observed[-1].to_dict(),coupled_observation_mode_pass=True,
          caveat='Reaction forces are observations, NOT calibrated impact impulses; no sound/wear'),indent=2))


if __name__=='__main__':main()
