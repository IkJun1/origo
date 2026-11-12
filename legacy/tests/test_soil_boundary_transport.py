"""Cross-region soil-water exchange tests: real finite-pore owners, no ledger copies."""
import math
import random

import numpy as np
import pytest

from systema.g_ecology.ecohydrology import SoilWaterGrid
from systema.w_world.soil_boundary_transport import exchange_soil_region_boundaries as exchange


def soil(water, cap=1., diffusivity=.1):
    return SoilWaterGrid(np.array([[water]], dtype=float),
                         np.array([[cap]], dtype=float),
                         hydraulic_diffusivity_m2_s=diffusivity)


def run(grid, **overrides):
    return exchange(grid, **(dict(cell_pitch_m=1., duration_s=1.) | overrides))


def test_two_real_soil_owners_exchange_equal_opposite_volume():
    a, b = soil(1.), soil(0.)
    r = run({(0, 0): a, (1, 0): b})
    assert a.water_m3[0, 0] == pytest.approx(.9)
    assert b.water_m3[0, 0] == pytest.approx(.1)
    assert r['transferred_m3'] == pytest.approx(.1)
    assert r['total_before_m3'] == r['total_after_m3'] == 1.
    assert a.atmospheric_water_m3 == 0.


def test_flow_tracks_saturation_and_does_not_duplicate_water():
    a, b = soil(2., cap=4.), soil(.2, cap=1.)
    r = run({(0, 0): a, (1, 0): b})
    assert r['transferred_m3'] == pytest.approx(.03)
    assert a.water_m3[0, 0] == pytest.approx(1.97)
    assert b.water_m3[0, 0] == pytest.approx(.23)
    assert a.stored_water_m3 + b.stored_water_m3 == pytest.approx(2.2)


def test_per_region_diffusivity_uses_harmonic_interface_value():
    a, b = soil(1., diffusivity=.1), soil(0., diffusivity=.3)
    r = run({(0, 0): a, (0, 1): b})
    assert r['transferred_m3'] == pytest.approx(.15)
    assert a.water_m3[0, 0] == pytest.approx(.85)


def test_neighbor_visitation_order_and_three_region_flow():
    def result(order):
        grid = {k: soil(1. if k == (1, 1) else 0., diffusivity=.2)
                for k in order}
        report = run(grid)
        return {k: float(grid[k].water_m3[0, 0]) for k in sorted(grid)}, report
    points = ((1, 1), (0, 1), (2, 1), (8, 8))
    a, ar = result(points)
    b, br = result(points[::-1])
    assert a == b
    assert ar == br
    assert a == pytest.approx({(0, 1): .2, (1, 1): .6, (2, 1): .2, (8, 8): 0.})


def test_closed_missing_or_nonadjacent_neighbors():
    one = soil(.7)
    two = soil(.1)
    before = (one.water_m3.copy(), two.water_m3.copy())
    report = run({(0, 0): one, (2, 0): two})
    assert report['active_faces'] == 0
    assert np.array_equal(one.water_m3, before[0])
    assert np.array_equal(two.water_m3, before[1])


def test_zero_diffusivity_and_zero_time_do_not_move_water():
    for duration, d in ((0., .1), (1., 0.)):
        a, b = soil(1., diffusivity=d), soil(0., diffusivity=d)
        report = run({(0, 0): a, (1, 0): b}, duration_s=duration)
        assert report['transferred_m3'] == 0.
        assert (a.water_m3[0, 0], b.water_m3[0, 0]) == (1., 0.)


@pytest.mark.parametrize('value', [math.inf, math.nan, -1., False, 'invalid'])
def test_invalid_elapsed_time_does_not_mutate_any_owner(value):
    a, b = soil(1.), soil(0.)
    before = (a.to_dict(), b.to_dict())
    with pytest.raises(ValueError):
        run({(0, 0): a, (1, 0): b}, duration_s=value)
    assert (a.to_dict(), b.to_dict()) == before


def test_cfl_failure_has_no_partial_boundary_mutations():
    center = soil(1., diffusivity=.5)
    left, right = soil(0., diffusivity=.5), soil(0., diffusivity=.5)
    grids = {(1, 1): center, (0, 1): left, (2, 1): right}
    before = {k: v.to_dict() for k, v in grids.items()}
    with pytest.raises(ValueError, match='CFL'):
        run(grids)
    assert {k: v.to_dict() for k, v in grids.items()} == before


def test_mismatched_face_lengths_are_rejected_atomically():
    a = SoilWaterGrid(np.ones((2, 3)), np.full((2, 3), 2.),
                      hydraulic_diffusivity_m2_s=.1)
    b = SoilWaterGrid(np.zeros((2, 2)), np.full((2, 2), 2.),
                      hydraulic_diffusivity_m2_s=.1)
    old = a.to_dict(), b.to_dict()
    with pytest.raises(ValueError, match='mismatched'):
        run({(0, 0): a, (1, 0): b})
    assert (a.to_dict(), b.to_dict()) == old


def test_aliasing_one_soil_owner_across_regions_is_rejected():
    g = soil(.5)
    with pytest.raises(ValueError, match='owned'):
        run({(0, 0): g, (1, 0): g})


def test_actual_multi_cell_boundary_faces_are_consistent():
    a = SoilWaterGrid(np.array([[0., 0.], [1., .5]]),
                      np.ones((2, 2)), hydraulic_diffusivity_m2_s=.1)
    b = SoilWaterGrid(np.zeros((2, 2)), np.ones((2, 2)),
                      hydraulic_diffusivity_m2_s=.1)
    out = run({(0, 0): a, (1, 0): b})
    assert out['transferred_m3'] == pytest.approx(.15)
    assert out['active_faces'] == 2
    assert a.water_m3[1, 0] == pytest.approx(.9)
    assert a.water_m3[1, 1] == pytest.approx(.45)
    assert np.allclose(b.water_m3[0], [.1, .05])
    assert np.allclose(b.water_m3[1], [0., 0.])


def test_replay_after_snapshot_and_finite_pore_ownership():
    grids = {(i, j): soil((i + 2*j + 1)/10., diffusivity=.2)
             for i in range(3) for j in range(3)}
    original = {k: soil(0.) for k in grids}
    for k, grid in grids.items():
        original[k] = SoilWaterGrid.from_dict(grid.to_dict())
    report = run(grids)
    assert report['transferred_m3'] > 0.
    assert report == run(original)
    assert {k: g.to_dict() for k, g in grids.items()} == {k: g.to_dict() for k, g in original.items()}


def test_random_closed_region_grids_preserve_total_and_nonnegative_capacity():
    rng = random.Random(413)
    for _ in range(80):
        keys = [(i, j) for i in range(3) for j in range(3)]
        rng.shuffle(keys)
        grids = {k: soil(rng.random()*.5, diffusivity=.1)
                 for k in keys}
        total = math.fsum(g.stored_water_m3 for g in grids.values())
        for step in range(4):
            run(grids)
            assert math.fsum(g.stored_water_m3 for g in grids.values()) == pytest.approx(total, rel=2e-14)
            assert all(0. <= g.water_m3[0, 0] <= g.capacity_m3[0, 0] for g in grids.values())
