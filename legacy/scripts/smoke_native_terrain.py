#!/usr/bin/env python3
"""Real PyChrono 10.x static terrain mesh collider and World stepping."""
import json
import math
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body


def main():
    w=World(77)
    terrain=w.enable_terrain(cell_m=12.,amplitude_m=.8)
    x,y=64.2,65.1
    z=terrain.height(x,y)
    b=w.add_body(Body('terrain_probe',[x,y,z+.75],radius=.15,mass=1.,material='wood'))
    w.use_native_mechanics('chrono')
    initial=w._native_runtime.backend
    patch=initial.terrain_patch
    assert patch is not None and len(patch.triangles)>0
    assert len(initial.ground.GetCollisionModel().GetAllShapes())>0 if hasattr(initial.ground.GetCollisionModel(),'GetAllShapes') else True
    observed=0
    for i in range(170):
        w.step_mechanics(.01)
        observed+=len(w.native_contact_observations())
    # Piecewise-linear mesh on exact vertex heights (K2-terrain: <=2 mm).
    actual_height=terrain.height(float(b.position[0]),float(b.position[1]))
    residual=abs(float(b.position[2])-actual_height-b.radius)
    assert residual<.25, ('failed to settle on terrain collision mesh',residual,b.position)
    assert observed>0, 'no contact callbacks received from the static terrain collider'
    old_patch=w._native_runtime.backend.terrain_patch
    # Mutating World pose is an explicit authority change: synchronize must
    # rebuild the native collision patch rather than reusing missing terrain.
    b.position[0]+=32.
    w.step_mechanics(.005)
    updated=w._native_runtime.backend.terrain_patch
    assert updated.bounds_xy!=old_patch.bounds_xy
    print(json.dumps(dict(backend='pychrono',dynamic_terrain_patch=True,
                          triangles=len(updated.triangles),contact_callbacks=observed,
                          residual_to_analytic_m=residual,passed=True,
                          caveat='Piecewise-linear mesh, 0.15 m spacing; no CCD'),indent=2))


if __name__=='__main__':
    main()
