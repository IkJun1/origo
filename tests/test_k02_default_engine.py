"""K02: Chrono is the World's default authoritative engine; SYSTEMA_MECHANICS=cpu selects the baseline."""
import json
import sys

import numpy as np
import pytest

pytest.importorskip('pychrono')

from systema.k_mechanics.engines import MissingBackend
from systema.k_mechanics.mechanics import Body
from systema.w_world.world import World


def test_default_is_chrono_and_the_environment_or_argument_selects_the_cpu(monkeypatch):
    monkeypatch.delenv('SYSTEMA_MECHANICS', raising=False)
    assert World().mechanics_backend == 'chrono'
    assert World(mechanics='cpu').mechanics_backend == 'cpu'
    monkeypatch.setenv('SYSTEMA_MECHANICS', 'cpu')
    assert World().mechanics_backend == 'cpu'
    assert World(mechanics='chrono').mechanics_backend == 'chrono'
    monkeypatch.setenv('SYSTEMA_MECHANICS', 'bullet')
    with pytest.raises(ValueError, match='SYSTEMA_MECHANICS'):
        World()


def test_missing_chrono_fails_instead_of_falling_back_to_the_cpu(monkeypatch):
    monkeypatch.delenv('SYSTEMA_MECHANICS', raising=False)
    monkeypatch.setitem(sys.modules, 'pychrono', None)      # import pychrono now raises ImportError
    with pytest.raises(MissingBackend):
        World()


def test_snapshots_restore_their_engine_and_old_snapshots_restore_on_the_cpu(monkeypatch):
    monkeypatch.delenv('SYSTEMA_MECHANICS', raising=False)
    for engine in ('cpu', 'chrono'):
        saved = World(mechanics=engine).to_dict()
        assert saved['mechanics_engine'] == engine
        assert World.from_dict(saved).mechanics_backend == engine
    saved.pop('mechanics_engine')
    assert World.from_dict(saved).mechanics_backend == 'cpu'


def test_two_replays_of_one_chrono_snapshot_are_bitwise_identical(monkeypatch):
    monkeypatch.delenv('SYSTEMA_MECHANICS', raising=False)
    w = World(3)
    w.mechanics.ground_material = 'granite'
    w.add_body(Body('ball', (64., 64., .6), velocity=(.3, 0., 0.), radius=.1, mass=1., material='iron'))
    for _ in range(200):
        w.step_mechanics(1e-3)
    saved = json.loads(json.dumps(w.to_dict()))
    runs = []
    for _ in range(2):
        replay = World.from_dict(saved)
        for _ in range(300):
            replay.step_mechanics(1e-3)
        runs.append(json.dumps(replay.to_dict(), sort_keys=True))
    assert runs[0] == runs[1]
