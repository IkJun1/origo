#!/usr/bin/env python3
"""Run actual PyChrono as the authoritative World stepper (no mocks)."""
import json
import numpy as np
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.vec import v3


def main():
    w=World();w.mechanics.ground_z=-100.
    b=w.add_body(Body('moving_sphere',v3(2,2,3),v3(.1,0,0),radius=.15,mass=2))
    w.use_native_mechanics('chrono')  # MissingBackend is a real failure here.
    b.force[:]=v3(4,0,0)
    w.advance(.05,physics_step=.01)
    assert w.mechanics_backend=='chrono'
    assert np.all(np.isfinite(b.position)) and np.all(np.isfinite(b.orientation))
    assert b.position[0]>2.005 and b.position[2]<3.
    assert np.linalg.norm(b.orientation)==np.linalg.norm(b.orientation) and abs(np.linalg.norm(b.orientation)-1.)<1e-6
    w.add_body(Body('new_sphere',v3(5,2,3),radius=.1,mass=1))
    w.advance(.01,physics_step=.01)
    assert set(w._native_runtime.backend.map)=={'moving_sphere','new_sphere'}
    w.mechanics.remove('new_sphere')
    w.advance(.01,physics_step=.01)
    assert set(w._native_runtime.backend.map)=={'moving_sphere'}
    assert w._native_runtime.rebuild_count==3
    report=dict(backend='chrono',scope='actual sphere-only authoritative World.advance',
                passed=True,position_m=b.position.tolist(),velocity_m_s=b.velocity.tolist(),
                rebuilds=w._native_runtime.rebuild_count,steps=w._native_runtime.step_count,
                caveat='No voxel mesh, constraints, per-contact events, or coupled simulator native mode.')
    print(json.dumps(report,indent=2))

if __name__=='__main__':main()
