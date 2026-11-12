"""Persistent World clock must reject bad inputs before changing state."""
import math

import pytest

from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body


@pytest.mark.parametrize('method, kwargs', [
    ('advance', {'seconds': -1.}),
    ('advance', {'seconds': math.nan}),
    ('advance', {'seconds': math.inf}),
    ('advance', {'seconds': -math.inf}),
    ('advance', {'seconds': True}),
    ('advance', {'seconds': 1., 'physics_step': 0.}),
    ('advance', {'seconds': 1., 'physics_step': -1.}),
    ('advance', {'seconds': 1., 'physics_step': math.nan}),
    ('advance', {'seconds': 1., 'physics_step': math.inf}),
    ('advance_calendar', {'days': -1}),
    ('advance_calendar', {'days': 1.5}),
    ('advance_calendar', {'days': math.nan}),
    ('advance_calendar', {'days': math.inf}),
    ('advance_calendar', {'days': True}),
])
def test_invalid_clock_input_never_changes_world_state(method, kwargs):
    world = World(200)
    before = world.to_dict()
    with pytest.raises(ValueError):
        getattr(world, method)(**kwargs)
    assert world.to_dict() == before


def test_overflow_checks_for_calendar_and_reference_mechanics():
    world = World(201)
    before = world.to_dict()
    with pytest.raises(ValueError, match='overflow'):
        world.advance_calendar(1e307)
    assert world.to_dict() == before
    world.add_body(Body('ball', (0, 0, 2)))
    before = world.to_dict()
    with pytest.raises(ValueError, match='too many active physics steps'):
        world.advance(1., physics_step=1e-12)
    assert world.to_dict() == before


def test_valid_clock_and_calendar_intervals_preserve_existing_semantics():
    world = World(202)
    world.advance(0.)
    world.advance_calendar(0)
    assert world.time == 0.
    world.advance(.25)
    world.advance_calendar(2)
    assert world.time == pytest.approx(.25 + 2*86400.)


def test_existing_near_overflow_world_clock_is_not_mutated():
    world = World(203)
    world.time = 1e308
    old = world.to_dict()
    with pytest.raises(ValueError, match='overflow'):
        world.advance(1e308)
    assert world.to_dict() == old
