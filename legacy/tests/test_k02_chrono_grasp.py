"""K02: Chrono integrates the CPU grasp law (NUMERICS 7, K2-grasp, fixed before the run)."""
import math

import numpy as np
import pytest

pytest.importorskip('pychrono')

from systema.k_mechanics.mechanics import Body, GraspConstraint
from systema.w_world.world import World

DT = 1e-3
# Fixed after the first run: with anchors at the centres the zero-length spring pulls the spheres into
# contact (r=0.05 m touched at once, r=0.01 m collided at 0.02 m), so the spring tests measured contact.
# Anchors now sit 0.05 m out on the facing sides: they can meet while the spheres stay 0.1 m apart.


def pair(gap, *, k=600., c=0., cap=1200., release_force=1800., release_gap=.30, speed=0., radius=.01):
    w = World(3)
    w.mechanics.gravity[:] = 0.
    w.mechanics.ground_z = -100.
    w.add_body(Body('a', (64., 64., 5.), velocity=(-speed, 0., 0.), radius=radius, mass=1., material='iron'))
    w.add_body(Body('b', (64.1 + gap, 64., 5.), velocity=(speed, 0., 0.), radius=radius, mass=1., material='iron'))
    w.mechanics.add_grasp(GraspConstraint('g', 'a', 'b', (.05, 0., 0.), (-.05, 0., 0.), stiffness_n_m=k,
                                          damping_n_s_m=c, maximum_force_n=cap,
                                          release_force_n=release_force, release_gap_m=release_gap))
    w.use_native_mechanics('chrono')
    return w


def gap(w):
    """Anchor distance (anchors on the line of centres, so the bodies do not rotate)."""
    return float(np.linalg.norm(w.mechanics.bodies['b'].position - w.mechanics.bodies['a'].position)) - .1


def test_undamped_grasp_keeps_its_period_and_momentum():
    # Amplitude 0.05 m, not the first 0.1 m: undamped anchors swing through each other to -0.1 m,
    # which brought the spheres into contact. The limit stays 1% of the amplitude.
    w = pair(.05)
    period = 2*math.pi*math.sqrt(.5/600.)
    for _ in range(round(period/DT)):
        w.step_mechanics(DT)
    assert abs(gap(w) - .05) <= 5e-4
    assert w.mechanics.contact_dissipation_j == 0.
    assert np.linalg.norm(w.mechanics.momentum()) <= 1e-12


def test_damped_grasp_heat_closes_the_energy_ledger():
    w = pair(.1, c=45.)
    start = w.mechanics.mechanical_energy_j() + w.mechanics.grasp_damping_heat_j
    for _ in range(500):
        w.step_mechanics(DT)
    m = w.mechanics
    assert m.grasp_damping_heat_j > 0.
    assert abs(m.mechanical_energy_j() + m.grasp_damping_heat_j - start) <= .01*.5*600.*.1**2


def test_grasp_breaks_past_its_release_gap_and_books_the_released_spring_energy():
    # Fixed after the first run: at 1 m/s the 174 N zero-length spring stops the pair 1.4 mm out, so it
    # never reached 0.30 m; reaching it needs >= 2.66 m/s (energy), so the anchors separate at 5 m/s.
    w = pair(.29, speed=2.5)
    for _ in range(50):
        w.step_mechanics(DT)
    assert w.mechanics.grasps == []
    released = w.mechanics.grasp_unresolved_release_energy_j
    assert .5*600.*.30**2 <= released <= .5*600.*.31**2


def test_grasp_force_is_capped():
    w = pair(.05, k=1e5, release_force=1e6, release_gap=1.)
    b = w.mechanics.bodies['b']
    w.step_mechanics(DT)
    assert abs(b.mass*b.velocity[0]) == pytest.approx(1200.*DT, rel=.01)
