"""K03 F2: World deformables integrated by Chrono FEA with automatic contact (NUMERICS 7, K3-fea)."""
import json

import numpy as np
import pytest

pytest.importorskip('pychrono')

from systema.s_solids.dynamic_fem import DynamicTetSolid
from systema.s_solids.fem import TetModel
from systema.k_mechanics.mechanics import Body
from systema.units import G
from systema.w_world.world import World

DT = 1e-3


def beam_world(native):
    world = World(4)
    world.mechanics.gravity[:] = 0.
    world.mechanics.ground_z = -100.
    mesh = TetModel.cube(10, 2, 2, .1)
    fixed = np.flatnonzero(np.isclose(mesh.xyz[:, 0], 0.))
    tip = np.flatnonzero(np.isclose(mesh.xyz[:, 0], 1.))
    loads = np.zeros_like(mesh.xyz)
    loads[tip, 2] = -100./len(tip)
    solid = DynamicTetSolid(mesh, 1e9, .3, 1000., fixed)
    solid.set_initial_state(displacement_m=mesh.solve(1e9, .3, fixed, loads).displacement.reshape(-1, 3))
    world.add_deformable('beam', solid, (64., 64., 5.), material='oak')
    world.add_body(Body('far', (70., 64., 5.), radius=.05))
    if native:
        world.use_native_mechanics('chrono')
    return world, solid, tip


def trace(world, solid, tip, steps):
    out = []
    for _ in range(steps):
        before = solid.geometry_revision
        world.step_mechanics(DT)
        assert solid.geometry_revision > before
        out.append(solid.displacement_m[tip, 2].mean())
    return np.array(out)


def period(z):
    up = [i for i in range(1, len(z)) if z[i-1] < 0 <= z[i]]
    assert len(up) >= 2                                           # precondition: it oscillated
    return np.diff(up).mean()*DT


def test_cantilever_on_chrono_fea_matches_the_cpu_baseline():
    cpu_world, cpu_solid, tip = beam_world(False)
    native_world, native_solid, _ = beam_world(True)
    start = cpu_solid.displacement_m[tip, 2].mean()
    cpu, native = trace(cpu_world, cpu_solid, tip, 120), trace(native_world, native_solid, tip, 120)
    assert abs(period(native)/period(cpu) - 1) <= .01
    assert abs(native[-1] - cpu[-1]) <= .05*abs(start)
    surface = native_world.deformable_surface('beam')
    assert np.abs(surface.vertices_m - (native_world.deformable_origins['beam'] + native_solid.node_position_local_m)).max() <= 1e-12


def granite_block(fixed_bottom, cells=(4, 4, 2), pitch=.05):
    mesh = TetModel.cube(*cells, pitch)
    fixed = np.flatnonzero(np.isclose(mesh.xyz[:, 2], 0.)) if fixed_bottom else ()
    return DynamicTetSolid(mesh, 55e9, .22, 2700., fixed)


def test_rigid_ball_bounces_off_a_deformable_block_without_entering_it():
    world = World(4)
    world.mechanics.ground_z = 0.
    block = granite_block(True)
    world.add_deformable('block', block, (64., 64., 0.), material='granite')
    top, radius = .1, .03
    ball = world.add_body(Body('ball', (64.1, 64.1, top + radius + .005), velocity=(0., 0., -np.sqrt(2*G*.05)),
                               radius=radius, mass=7874*4/3*np.pi*radius**3, material='iron'))
    world.use_native_mechanics('chrono')
    energy = lambda: (.5*ball.mass*ball.velocity @ ball.velocity + ball.mass*G*ball.position[2]
                      + block.total_energy_j)
    before = energy()
    lowest, moved, bounced = 1., 0., False
    for _ in range(50):
        world.step_mechanics(DT)
        lowest = min(lowest, ball.position[2])
        moved = max(moved, float(np.abs(block.displacement_m).max()))
        bounced |= ball.velocity[2] > 0
    assert bounced                                                # precondition: contact happened
    assert lowest >= top + radius - 1e-3 and moved > 0
    assert energy() <= before


def test_restored_world_continues_like_the_uninterrupted_fea_run():
    world, solid, tip = beam_world(True)
    trace(world, solid, tip, 50)
    restored = World.from_dict(json.loads(json.dumps(world.to_dict())))
    restored.use_native_mechanics('chrono')
    trace(world, solid, tip, 50)
    trace(restored, restored.deformables['beam'], tip, 50)
    assert np.abs(world.deformables['beam'].node_position_local_m
                  - restored.deformables['beam'].node_position_local_m).max() <= 1e-6


def test_free_deformable_block_lands_on_the_ground():
    world = World(4)
    world.mechanics.ground_z = 0.
    block = granite_block(False, cells=(2, 2, 2))
    world.add_deformable('block', block, (64., 64., .002), material='granite')
    world.add_body(Body('far', (70., 64., .05), radius=.05))
    world.use_native_mechanics('chrono')
    lowest = []
    for _ in range(100):
        world.step_mechanics(DT)
        lowest.append(float((world.deformable_origins['block'] + block.node_position_local_m)[:, 2].min()))
    assert min(lowest) >= -1e-3 and abs(lowest[-1]) <= 1e-3
    assert block.linear_momentum_n_s[2] > -block.node_mass_kg.sum()*G*.1*.5   # precondition: it stopped falling
