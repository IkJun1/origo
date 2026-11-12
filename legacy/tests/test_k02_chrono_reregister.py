"""K02: Chrono collision shapes follow carving, deletion and restore (NUMERICS 7, K2-rereg)."""
import json
import math

import numpy as np
import pytest

pytest.importorskip('pychrono')

from systema.m_matter.geometry import VoxelSolid
from systema.k_mechanics.mechanics import Body
from systema.w_world.world import World

ON_PLATE, ON_GROUND = .55 + .04, .04
DT = 1e-3


def scene():
    world = World(5)
    world.mechanics.ground_z = 0.
    plate = VoxelSolid.block((.3, .3, .1), .1, 'granite')
    world.add_body(Body('plate', (64., 64., .5), material='granite', static=True), plate)
    world.add_body(Body('ball', (64., 64., .8), radius=.04, mass=7874*4/3*math.pi*.04**3, material='iron'))
    world.use_native_mechanics('chrono')
    run(world, .6)
    return world, plate


def run(world, seconds):
    for _ in range(round(seconds/DT)):
        world.step_mechanics(DT)


def height(world):
    return float(world.mechanics.bodies['ball'].position[2])


def test_ball_rests_on_the_plate_then_falls_through_a_carved_hole():
    world, plate = scene()
    assert abs(height(world) - ON_PLATE) <= 1e-3
    cells = plate.cells.copy()
    cells[1, 1, 0] = False
    plate.edit(cells=cells)
    world.refresh_body_geometry('plate')
    run(world, .6)
    assert world._native_runtime.rebuild_count >= 2 and abs(height(world) - ON_GROUND) <= 1e-3


def test_deleted_plate_stops_colliding():
    world, _ = scene()
    world.mechanics.remove('plate')
    world.geometry.pop('plate')
    run(world, .6)
    assert abs(height(world) - ON_GROUND) <= 1e-3


def test_restored_world_continues_like_the_uninterrupted_run():
    world, _ = scene()
    restored = World.from_dict(json.loads(json.dumps(world.to_dict())))
    restored.use_native_mechanics('chrono')
    run(world, .3)
    run(restored, .3)
    a, b = world.mechanics.bodies['ball'].position, restored.mechanics.bodies['ball'].position
    assert np.linalg.norm(a - b) <= 1e-3
