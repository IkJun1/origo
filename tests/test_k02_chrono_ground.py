"""K02: real Chrono NSC ground contact and reaction calibration (NUMERICS 7, K2-ground)."""
import numpy as np
import pytest

pytest.importorskip('pychrono')

from systema.engines import ChronoCompoundBodies
from systema.mechanics import Body
from systema.units import G
from systema.world import World


@pytest.mark.parametrize('dt', [1e-3, 2e-4])
@pytest.mark.parametrize('xy', [(64., 64.), (4000., 4000.)])
def test_resting_ball_stays_on_flat_ground_anywhere(xy, dt):
    engine = ChronoCompoundBodies([Body('ball', (*xy, .1), radius=.1, mass=1., material='iron')], ground_z=0.)
    worst = 0.
    for _ in range(round(1./dt)):
        engine.step(dt)
        worst = max(worst, abs(engine.states()['ball']['position'][2] - .1))
    assert worst <= 1e-5


@pytest.mark.parametrize('dt', [1e-3, 2e-4])
def test_normal_reaction_times_dt_is_the_contact_impulse(dt):
    engine = ChronoCompoundBodies([Body('ball', (64., 64., .5), radius=.1, mass=1., material='iron')], ground_z=0.)
    start = engine.states()['ball']['velocity'][2]
    impulse = elapsed = 0.
    for _ in range(round(.8/dt)):
        engine.step(dt)
        elapsed += dt
        impulse += sum(o.reaction_local[0]*o.substep_dt_s for o in engine.contact_observations)
    required = 1.*(engine.states()['ball']['velocity'][2] - start) + 1.*G*elapsed
    assert impulse > 0 and abs(impulse/required - 1) <= 1e-4


@pytest.mark.parametrize('dt', [1e-3, 2e-4])
def test_ground_patch_follows_a_body_that_leaves_it(dt):
    world = World(3)
    world.mechanics.ground_z = 0.
    # Rolling without slip (w = v/r): NSC's cone relaxation lifts a *sliding* contact (see DEV_MEMORY).
    world.add_body(Body('ball', (64., 64., .1), velocity=(30., 0., 0.), angular_velocity=(0., 300., 0.),
                        radius=.1, mass=1., material='iron'))
    world.use_native_mechanics('chrono')
    worst = 0.
    for _ in range(round(1./dt)):
        world.step_mechanics(dt)
        worst = max(worst, abs(world.mechanics.bodies['ball'].position[2] - .1))
    assert world._native_runtime.rebuild_count >= 2 and worst <= 1e-5
    assert world.mechanics.bodies['ball'].position[0] > 80.
