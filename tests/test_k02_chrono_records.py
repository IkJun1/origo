"""K02: Chrono contact records carry CPU `Contact` meaning (NUMERICS 7, K2-rec, fixed before the run)."""
import math
import time

import numpy as np
import pytest

pytest.importorskip('pychrono')

from systema.k_mechanics import chrono_accumulator
from systema.m_matter.geometry import VoxelSolid
from systema.k_mechanics.mechanics import Body
from systema.units import G
from systema.w_world.world import World

DT = 1e-3


def world(ground='granite', gravity=True):
    w = World(3)
    w.mechanics.ground_z = 0. if gravity else -100.
    w.mechanics.ground_material = ground
    if not gravity:
        w.mechanics.gravity[:] = 0.
    return w


def step_checking_momentum(w, calls):
    """Every call: recorded impulses + (F_ext + m g) dt explain each awake body's m dv."""
    worst = 0.
    records = []
    w.stepping_s = 0.
    for _ in range(calls):
        before = {k: b.velocity.copy() for k, b in w.mechanics.bodies.items()}
        loads = {k: b.force.copy() for k, b in w.mechanics.bodies.items()}
        start = time.perf_counter()
        out = w.step_mechanics(DT)
        w.stepping_s += time.perf_counter() - start
        records += out
        sleeping = w._native_runtime.backend.sleeping
        for key, body in w.mechanics.bodies.items():
            if body.static or key in sleeping:
                continue
            impulse = sum((c.impulse_on_a for c in out if c.a == key), np.zeros(3))
            impulse -= sum((c.impulse_on_a for c in out if c.b == key), np.zeros(3))
            change = body.mass*(body.velocity - before[key])
            error = np.linalg.norm(impulse + (loads[key] + body.mass*w.mechanics.gravity)*DT - change)
            worst = max(worst, error/(.01*np.linalg.norm(change) + 1e-9))
    return worst, records


def test_drop_records_explain_momentum_and_close_the_energy_ledger():
    w = world()
    w.add_body(Body('ball', (64., 64., .6), radius=.1, mass=1., material='iron'))
    w.use_native_mechanics('chrono')
    start = w.mechanics._accounted_energy_j()
    worst, records = step_checking_momentum(w, 400)
    assert records and worst <= 1.
    assert all(c.a == 'ball' and c.b is None and c.normal[2] == pytest.approx(1.) for c in records)
    assert records[0].material_a == 'iron' and records[0].material_b == 'granite'
    assert records[0].relative_speed < -3.        # falling 0.5 m: approach ~ -3.1 m/s
    impact = 1.*G*.5
    assert abs(w.mechanics._accounted_energy_j() - start) <= .01*impact
    assert w.mechanics.contact_dissipation_j > .5*impact


def test_head_on_pair_record_has_the_approach_speed_and_closes_the_ledger():
    w = world(gravity=False)
    w.add_body(Body('a', (64., 64., 5.), velocity=(1., 0., 0.), radius=.1, mass=1., material='iron'))
    w.add_body(Body('b', (64.21, 64., 5.), velocity=(-1., 0., 0.), radius=.1, mass=1., material='iron'))
    w.use_native_mechanics('chrono')
    start = w.mechanics._accounted_energy_j()
    worst, records = step_checking_momentum(w, 200)
    assert records and worst <= 1.
    assert {records[0].a, records[0].b} == {'a', 'b'}
    assert records[0].relative_speed == pytest.approx(-2., rel=.01)
    assert abs(w.mechanics._accounted_energy_j() - start) <= .01*(.5*.5*2.**2)


def test_resting_box_books_no_contact_heat():
    w = world()
    box = w.add_body(Body('box', (64., 64., .05), material='granite'), VoxelSolid.block((.1,)*3, .1, 'granite'))
    w.use_native_mechanics('chrono')
    for _ in range(50):                     # settle into the static overlap
        w.step_mechanics(DT)
    before = w.mechanics.contact_dissipation_j
    for _ in range(100):
        assert w.step_mechanics(DT)         # still awake and touching: the window means something
        assert 'box' not in w._native_runtime.backend.sleeping
    assert w.mechanics.contact_dissipation_j - before <= box.mass*G*1e-6


def pile():
    w = world()
    for k in range(54):
        layer, cell = divmod(k, 18)
        x, y = 64. + (cell % 6)*.15, 64. + (cell//6)*.15 + layer*.05
        z = .3 + layer*.3
        if k % 2:
            w.add_body(Body(f'b{k}', (x, y, z), radius=.05, mass=2700*4/3*math.pi*.05**3, material='granite'))
        else:
            w.add_body(Body(f'b{k}', (x, y, z), material='granite'), VoxelSolid.block((.1,)*3, .1, 'granite'))
    w.use_native_mechanics('chrono')
    return w


def test_pile_records_explain_every_body_and_cost_at_most_thirty_percent(monkeypatch):
    w = pile()
    worst, records = step_checking_momentum(w, 1000)
    with_records = w.stepping_s                 # step calls only, not this test's own checks
    assert records and worst <= 1.
    monkeypatch.setattr(chrono_accumulator.ContactAccumulator, 'report', lambda self, h, substep: None)
    monkeypatch.setattr(chrono_accumulator.ContactAccumulator, 'fetch', lambda self: [])
    w = pile()
    start = time.perf_counter()
    for _ in range(1000):
        w.step_mechanics(DT)
    without = time.perf_counter() - start
    assert with_records <= 1.3*without, (with_records, without)
