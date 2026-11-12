"""K02: Chrono collides with a triangle mesh on the analytical terrain (NUMERICS 7, K2-terrain, fixed before the run)."""
import math
import time

import numpy as np
import pytest

pytest.importorskip('pychrono')

from systema.k_mechanics.mechanics import Body
from systema.k_mechanics.native_terrain import build_terrain_mesh_patch
from systema.units import G
from systema.w_world.world import World

sys_path = __import__('sys').path
sys_path.insert(0, 'scripts')
import validate_terrain_consistency as w1  # noqa: E402  (W1-cross scene builders)


def mesh_values(patch, x, y):
    """Height and unit normal of the patch's piecewise-linear surface at (x, y)."""
    h = patch.spacing_m
    x0, y0 = patch.bounds_xy[0], patch.bounds_xy[2]
    ny = round((patch.bounds_xy[3] - y0)/h) + 1
    z = patch.vertices[:, 2]
    i = np.floor((x - x0)/h).astype(int); j = np.floor((y - y0)/h).astype(int)
    u = (x - x0)/h - i; v = (y - y0)/h - j
    z00, z10, z01, z11 = (z[(i + a)*ny + j + b] for a, b in ((0, 0), (1, 0), (0, 1), (1, 1)))
    lower = u + v <= 1
    height = np.where(lower, z00 + u*(z10 - z00) + v*(z01 - z00), z11 + (1 - u)*(z01 - z11) + (1 - v)*(z10 - z11))
    gx = np.where(lower, z10 - z00, z11 - z01)/h
    gy = np.where(lower, z01 - z00, z11 - z10)/h
    normal = np.column_stack((-gx, -gy, np.ones_like(gx)))
    return height, normal/np.linalg.norm(normal, axis=1)[:, None]


@pytest.mark.parametrize('cell,amplitude,steep_spot', [(16., 6., False), (16., 6., True), (32., 4., False)])
def test_mesh_stays_within_two_millimetres_of_the_terrain(cell, amplitude, steep_spot):
    # The W1 steep spot was added after the first run: (200, 200) alone missed the largest errors.
    world = World(7)
    terrain = world.enable_terrain(cell_m=cell, amplitude_m=amplitude)
    x, y = w1.find_spot(terrain, True) if steep_spot else (200., 200.)
    patch = build_terrain_mesh_patch(terrain, [Body('probe', (x, y, 0.), radius=1.)])
    rng = np.random.default_rng(0)
    lo_x, hi_x, lo_y, hi_y = patch.bounds_xy
    x = rng.uniform(lo_x, hi_x - 1e-9, 20000); y = rng.uniform(lo_y, hi_y - 1e-9, 20000)
    height, normal = mesh_values(patch, x, y)
    exact, gx, gy, _ = terrain.sample_many(x, y)
    true = np.column_stack((-gx, -gy, np.ones_like(gx)))
    true /= np.linalg.norm(true, axis=1)[:, None]
    assert np.abs(height - exact).max() <= 2e-3
    assert np.abs(normal - true).max() <= .015


# Known limit, kept failing on purpose (strict): Bullet's internal-edge contacts. A 1 m, 33 t ball presses
# ~0.1 m of ground and spans several triangles (record normal tilted up to 0.13, it rolls 1.9 cm in 2 s
# on flat mesh ground); a 0.1 m ball whose W1 spot lies exactly on a mesh grid line lands on an edge
# (normal off by 0.030). Sphere-swept triangles removed the tilt but tripled the drift (tried).
INTERNAL_EDGES = pytest.mark.xfail(strict=True, reason='Bullet internal-edge contacts on the terrain mesh')


@pytest.mark.parametrize('steep,radius', [pytest.param(True, .1, marks=INTERNAL_EDGES), (False, .1),
                                          pytest.param(True, 1., marks=INTERNAL_EDGES),
                                          pytest.param(False, 1., marks=INTERNAL_EDGES)])
def test_w01_contacts_on_chrono_lie_on_the_terrain_within_the_mesh_error(steep, radius):
    # Placed along the surface normal (changed after the first run): W1 lifts the ball vertically,
    # so on the 0.55 slope a 1 m ball started 0.11 m inside the ground, which the CPU's projection
    # absorbs but Chrono's Hertz contact turns into an explosion.
    world = w1.steep_world()
    x, y = w1.find_spot(world.terrain, steep)
    sample = world.terrain.sample(x, y)
    centre = np.array([x, y, sample.height_m]) + (radius + .02)*np.asarray(sample.normal)
    world.add_body(Body('ball', centre, radius=radius, mass=radius**3*8000., material='iron'))
    world.use_native_mechanics('chrono')
    count = 0
    for _ in range(400):
        for c in world.step_mechanics(1e-3):
            sample = world.terrain.sample(c.point[0], c.point[1])
            assert abs(c.point[2] - sample.height_m) <= 2e-3 + c.penetration_m
            assert np.abs(np.asarray(sample.normal) - c.normal).max() <= .015
            assert c.material_b == sample.material
            count += 1
    assert count >= 1


def test_ball_rolls_over_mesh_edges_like_on_a_plane():
    world = World(3)
    world.enable_terrain(amplitude_m=0.)
    theta = math.radians(20)
    world.mechanics.gravity[:] = [G*math.sin(theta), 0., -G*math.cos(theta)]
    ball = world.add_body(Body('ball', (64., 64., .1), radius=.1, mass=1., material='iron'))
    world.use_native_mechanics('chrono')
    for _ in range(2000):
        world.step_mechanics(1e-3)
    assert ball.position[0] - 64. > 4.
    assert ball.velocity[0] == pytest.approx(5/7*G*math.sin(theta)*2., rel=.01)


def test_patch_around_one_body_builds_in_fifty_milliseconds():
    world = World(77)
    terrain = world.enable_terrain(cell_m=12., amplitude_m=.8)
    body = Body('probe', (64.2, 65.1, 1.), radius=.15)
    build_terrain_mesh_patch(terrain, [body])
    start = time.perf_counter()
    build_terrain_mesh_patch(terrain, [body])
    assert time.perf_counter() - start <= .05
