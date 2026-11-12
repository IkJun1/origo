"""K02: real Chrono SMC contact against Hertz and Coulomb references (NUMERICS 7, K2-smc)."""
import math

import numpy as np
import pytest

pytest.importorskip('pychrono')

from systema.k_mechanics.engines import ChronoCompoundBodies
from systema.m_matter.geometry import VoxelSolid
from systema.m_matter.materials import get_material
from systema.k_mechanics.mechanics import Body
from systema.units import G
from systema.w_world.world import World


def hertz_static_overlap(mass, radius, ball, ground):
    a, b = get_material(ball), get_material(ground)
    e_star = 1/((1 - a.poisson**2)/a.young + (1 - b.poisson**2)/b.young)
    return (9*(mass*G)**2/(16*radius*e_star**2))**(1/3)


SINK = hertz_static_overlap(1., .1, 'iron', 'soil')


def ball_world(position, velocity=(0., 0., 0.), spin=(0., 0., 0.)):
    world = World(3)
    world.mechanics.ground_z = 0.
    world.add_body(Body('ball', position, velocity=velocity, angular_velocity=spin, radius=.1, mass=1., material='iron'))
    world.use_native_mechanics('chrono')
    return world, world.mechanics.bodies['ball']


@pytest.mark.parametrize('dt', [1e-3, 2e-4])
@pytest.mark.parametrize('xy', [(64., 64.), (4000., 4000.)])
def test_resting_ball_settles_to_the_hertz_overlap_anywhere(xy, dt):
    world, ball = ball_world((*xy, .1))
    for _ in range(round(1./dt)):
        world.step_mechanics(dt)
    assert abs((.1 - ball.position[2])/SINK - 1) <= .1
    assert np.abs(ball.velocity).max() <= 1e-6


@pytest.mark.parametrize('dt', [1e-3, 2e-4])
def test_summed_reaction_times_dt_matches_the_momentum_balance(dt):
    engine = ChronoCompoundBodies([Body('ball', (64., 64., .5), radius=.1, mass=1., material='iron')], ground_z=0.)
    engine.report_every_substep = True
    start = engine.states()['ball']['velocity'][2]
    impulse = elapsed = 0.
    for _ in range(round(.4/dt)):      # lands at ~0.29 s; a sleeping body reports no contact and feels no gravity
        engine.step(dt)
        elapsed += dt
        impulse += sum(o.reaction_local[0]*o.substep_dt_s for o in engine.contact_observations)
    assert not engine.map['ball'].IsSleeping()
    required = engine.states()['ball']['velocity'][2] - start + G*elapsed
    assert abs(impulse/required - 1) <= .01


@pytest.mark.parametrize('dt', [1e-3, 2e-4])
def test_ground_patch_follows_a_rolling_body(dt):
    world, ball = ball_world((64., 64., .1 - SINK), velocity=(30., 0., 0.), spin=(0., 300., 0.))
    worst = 0.
    for _ in range(round(1./dt)):
        world.step_mechanics(dt)
        worst = max(worst, abs(ball.position[2] - (.1 - SINK)))
    # The patch now follows by re-centring the ground (no engine rebuild); before that, by rebuilds.
    runtime = world._native_runtime
    assert runtime.backend.ground_moves >= 2 and runtime.rebuild_count == 1
    assert worst <= 1e-3 and ball.position[0] > 80.


@pytest.mark.parametrize('dt', [1e-3, 2e-4])
def test_sliding_ball_rolls_at_five_sevenths_without_lifting(dt):
    world, ball = ball_world((64., 64., .1 - SINK), velocity=(1., 0., 0.))
    lift = 0.
    for _ in range(round(.5/dt)):
        world.step_mechanics(dt)
        lift = max(lift, ball.position[2] - (.1 - SINK))
    assert abs(ball.velocity[0]/(5/7) - 1) <= .01 and lift <= 1e-3


@pytest.mark.parametrize('dt', [1e-3, 2e-4])
def test_box_held_by_static_friction_on_a_slope_stops(dt):
    theta = math.radians(15)
    world = World(3)
    world.mechanics.ground_z = 0.
    world.mechanics.ground_material = 'granite'
    world.mechanics.gravity[:] = [G*math.sin(theta), 0., -G*math.cos(theta)]
    box = world.add_body(Body('box', (64., 64., .05), material='granite'), VoxelSolid.block((.1,)*3, .1, 'granite'))
    world.use_native_mechanics('chrono')
    start = box.position.copy()
    for _ in range(round(2./dt)):
        world.step_mechanics(dt)
    assert np.abs(box.velocity).max() <= 1e-6 and abs(box.position[0] - start[0]) <= 1e-3


@pytest.mark.parametrize('dt', [1e-3, 2e-4])
def test_a_sleeping_body_wakes_when_struck(dt):
    theta = math.radians(15)
    world = World(3)
    world.mechanics.ground_z = 0.
    world.mechanics.ground_material = 'granite'
    world.mechanics.gravity[:] = [G*math.sin(theta), 0., -G*math.cos(theta)]
    box = world.add_body(Body('box', (64., 64., .05), material='granite'), VoxelSolid.block((.1,)*3, .1, 'granite'))
    # Present from the start (no rebuild): falls ~7 m and lands after the box has slept.
    # Tilted gravity drifts it +x by (drop height) * tan(theta) on the way down.
    world.add_body(Body('ball', (64. - 6.95*math.tan(theta), 64., 7.1), radius=.05, mass=.5, material='iron'))
    world.use_native_mechanics('chrono')
    for _ in range(round(1./dt)):
        world.step_mechanics(dt)
    assert world._native_runtime.backend.map['box'].IsSleeping() and world._native_runtime.rebuild_count == 1
    fastest = 0.
    for _ in range(round(.6/dt)):
        world.step_mechanics(dt)
        fastest = max(fastest, float(np.abs(box.velocity).max()))
    assert world._native_runtime.rebuild_count == 1 and fastest > 1e-3


def test_empty_world_starts_on_chrono_and_grounds_its_first_body():
    world = World(3)
    world.mechanics.ground_z = 0.
    world.use_native_mechanics('chrono')
    assert world.step_mechanics(1e-3) == []
    ball = world.add_body(Body('ball', (64., 64., .5), radius=.1, mass=1., material='iron'))
    for _ in range(1000):
        world.step_mechanics(1e-3)
    assert ball.position[2] == pytest.approx(.1 - SINK, abs=1e-4)
    del world.mechanics.bodies['ball']
    assert world.step_mechanics(1e-3) == []
