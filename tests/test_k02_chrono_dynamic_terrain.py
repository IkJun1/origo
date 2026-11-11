"""K02: Chrono's ground follows sediment/snow surface changes (progress checklist, criteria fixed before the run)."""
import numpy as np
import pytest

pytest.importorskip('pychrono')

from systema.k_mechanics.mechanics import Body
from systema.f_fluids.snowpack import Snowpack2D
from systema.w_world.world import World


def snowy_ball():
    w = World(5)
    terrain = w.enable_terrain(amplitude_m=.5)
    terrain.snowpack = Snowpack2D.uniform((8, 8), (60., 60.), 1.)
    z = terrain.height(64., 64.) + .1
    ball = w.add_body(Body('ball', (64., 64., z), radius=.1, mass=1., material='iron'))
    w.use_native_mechanics('chrono')
    for _ in range(300):                       # settle (and fall asleep)
        w.step_mechanics(1e-3)
    return w, terrain, ball


def test_ball_rides_up_on_accumulating_snow_without_rebuilding_the_engine():
    w, terrain, ball = snowy_ball()
    snow = terrain.snowpack
    per_call = .05/500*snow.snow_density*snow.dx**2/1000.     # 5 cm of snow over 500 calls
    rebuilds = w._native_runtime.rebuild_count
    start = terrain.height(64., 64.)
    for _ in range(500):
        snow.swe_m3 += per_call
        records = w.step_mechanics(1e-3)
        surface = terrain.height(*ball.position[:2])
        overlap = max((c.penetration_m for c in records), default=0.)
        assert abs(ball.position[2] - (surface + .1)) <= 2e-3 + 1e-3 + overlap
    assert terrain.height(64., 64.) - start == pytest.approx(.05, rel=1e-9)
    assert w._native_runtime.backend.terrain_updates >= 40
    assert w._native_runtime.rebuild_count == rebuilds


def test_unchanged_snow_never_swaps_the_ground():
    w, terrain, ball = snowy_ball()
    updates = w._native_runtime.backend.terrain_updates
    for _ in range(100):
        w.step_mechanics(1e-3)
    assert w._native_runtime.backend.terrain_updates == updates
