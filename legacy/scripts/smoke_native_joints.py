#!/usr/bin/env python3
"""REAL PyChrono ChLinkTSDA / World spring-damper joint smoke."""
import json
import numpy as np
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body,DistanceJoint
from systema.vec import v3


def main():
    w=World();w.mechanics.gravity=v3();w.mechanics.ground_z=-50.
    w.add_body(Body('spring_a',v3(3,3,3),mass=1.,radius=.1))
    w.add_body(Body('spring_b',v3(4.5,3,3),mass=1.,radius=.1))
    w.mechanics.joint(DistanceJoint('spring_a','spring_b',1.,stiffness=80.,damping=10.))
    w.use_native_mechanics('chrono')
    assert len(w._native_runtime.backend.links)==1
    initial=1.5
    distances=[]
    for _ in range(120):
        w.step_mechanics(.005)
        a=w.mechanics.bodies['spring_a'];b=w.mechanics.bodies['spring_b']
        distances.append(float(np.linalg.norm(b.position-a.position)))
    assert np.all(np.isfinite(distances))
    assert min(distances)<initial-.05, 'native spring did not contract the initially extended joint'
    # Joint changes cause a full native rebuild, never leave a stale TSDA.
    w.mechanics.joints[0].stiffness=30.
    w.step_mechanics(.005)
    assert w._native_runtime.rebuild_count==2
    assert len(w._native_runtime.backend.links)==1
    w.mechanics.joints.clear()
    w.step_mechanics(.005)
    assert len(w._native_runtime.backend.links)==0
    assert w._native_runtime.rebuild_count==3
    print(json.dumps(dict(backend='pychrono',actual_native_chlinktsda=True,
        initial_distance_m=initial,min_distance_m=min(distances),
        final_distance_m=distances[-1],rebuilds=w._native_runtime.rebuild_count,
        caveat='compliant spring-damper, not a rigid distance constraint'),indent=2))


if __name__=='__main__':main()
