"""Conservative region-face passive transport; closed-reference validation."""
import math
import pytest

from systema.w_world.regional_flux import RegionalFluxLedger
from systema.w_world.region_transport import schedule_passive_diffusion


def test_two_compartments_fick_flux_and_committed_conservation():
    ledger = RegionalFluxLedger()
    ledger.seed((5, 5), 'tracer_kg', 10.)
    ledger.seed((6, 5), 'tracer_kg', 0.)
    before = ledger.total('tracer_kg')
    tx, = schedule_passive_diffusion(
        ledger, resource='tracer_kg', volumes_m3={(5, 5): 10., (6, 5): 10.},
        diffusivity_m2_s=1., interface_area_m2=1., center_spacing_m=1., duration_s=1.)
    assert (tx.source, tx.target, tx.quantity) == ((5, 5), (6, 5), pytest.approx(1.))
    assert ledger.total('tracer_kg') == before  # scheduling is non-mutating
    ledger.catch_up(1)
    assert ledger.balances[(5, 5)]['tracer_kg'] == pytest.approx(9.)
    assert ledger.balances[(6, 5)]['tracer_kg'] == pytest.approx(1.)
    assert ledger.total('tracer_kg') == pytest.approx(before)
    assert RegionalFluxLedger.from_dict(ledger.to_dict()).to_dict() == ledger.to_dict()


def test_three_regions_simultaneous_symmetric_faces_independent_of_insertion_order():
    def evolve(order):
        q = RegionalFluxLedger()
        for c in order:
            q.seed(c, 'tracer_kg', 10. if c == (4, 4) else 0.)
        volumes = {c: 10. for c in order}
        txs = schedule_passive_diffusion(q, resource='tracer_kg', volumes_m3=volumes,
              diffusivity_m2_s=1., interface_area_m2=1., center_spacing_m=1., duration_s=1.)
        assert len(txs) == 2
        q.catch_up(1)
        return q.to_dict()
    coords = [(3, 4), (4, 4), (5, 4)]
    a = evolve(coords)
    b = evolve(coords[::-1])
    assert a == b
    got = {(r['x'], r['y']): r['resources']['tracer_kg'] for r in a['balances']}
    assert got == pytest.approx({(3, 4): 1., (4, 4): 8., (5, 4): 1.})


def test_cfl_guard_rejects_before_any_mutation_and_limits_nonnegative_stores():
    q = RegionalFluxLedger()
    q.seed((2, 2), 'tracer_kg', 10.)
    volumes = {(2, 2): 10., (2, 3): 10., (3, 2): 10.}
    before = q.to_dict()
    with pytest.raises(ValueError, match='CFL'):
        schedule_passive_diffusion(q, resource='tracer_kg', volumes_m3=volumes,
                diffusivity_m2_s=1., interface_area_m2=1., center_spacing_m=1., duration_s=6.)
    assert q.to_dict() == before
    schedule_passive_diffusion(q, resource='tracer_kg', volumes_m3=volumes,
            diffusivity_m2_s=1., interface_area_m2=1., center_spacing_m=1., duration_s=4.5)
    q.catch_up(1)
    assert q.total('tracer_kg') == pytest.approx(10.)
    assert all(data.get('tracer_kg', 0.) >= 0. for data in q.balances.values())


def test_closed_boundary_equal_concentration_and_zero_diffusivity():
    q = RegionalFluxLedger()
    q.seed((0, 0), 'tracer_kg', 4.)
    q.seed((1, 0), 'tracer_kg', 8.)
    volumes = {(0, 0): 2., (1, 0): 4., (4, 4): 1.}
    before = q.to_dict()
    assert schedule_passive_diffusion(q, resource='tracer_kg', volumes_m3=volumes,
        diffusivity_m2_s=3., interface_area_m2=1., center_spacing_m=1., duration_s=.1) == ()
    assert schedule_passive_diffusion(q, resource='tracer_kg', volumes_m3=volumes,
        diffusivity_m2_s=0., interface_area_m2=1., center_spacing_m=1., duration_s=1000) == ()
    assert q.to_dict() == before


@pytest.mark.parametrize('override', [
    {'duration_s': -1.}, {'duration_s': math.nan},
    {'diffusivity_m2_s': math.inf}, {'interface_area_m2': 0.},
    {'center_spacing_m': 0.}, {'volumes_m3': {(0, 0): 0., (1, 0): 1.}},
    {'volumes_m3': {(False, 0): 1., (1, 0): 1.}},
])
def test_invalid_physical_input_is_transactional(override):
    q = RegionalFluxLedger()
    q.seed((0, 0), 'tracer_kg', 1.)
    params = dict(resource='tracer_kg', volumes_m3={(0, 0): 1., (1, 0): 1.},
                  diffusivity_m2_s=.1, interface_area_m2=1., center_spacing_m=1., duration_s=1.)
    params.update(override)
    before = q.to_dict()
    with pytest.raises(ValueError):
        schedule_passive_diffusion(q, **params)
    assert q.to_dict() == before


def test_due_reservation_and_repeated_face_are_rejected_without_mutation():
    q = RegionalFluxLedger()
    q.seed((0, 0), 'tracer_kg', 10.)
    p = dict(resource='tracer_kg', volumes_m3={(0, 0): 10., (1, 0): 10.},
             diffusivity_m2_s=1., interface_area_m2=1., center_spacing_m=1., duration_s=1.)
    q.plan((0, 0), (1, 0), 'tracer_kg', 1., 0, 'already-planned')
    before = q.to_dict()
    with pytest.raises(ValueError, match='commit existing'):
        schedule_passive_diffusion(q, **p)
    assert q.to_dict() == before
    q.catch_up(1)
    schedule_passive_diffusion(q, **p)
    before_second = q.to_dict()
    with pytest.raises(ValueError, match='commit existing'):
        schedule_passive_diffusion(q, **p)
    assert q.to_dict() == before_second


def test_sparse_nonadjacent_regions_have_no_transport():
    q = RegionalFluxLedger()
    q.seed((0, 0), 'tracer_kg', 100.)
    volumes = {(0, 0): 10., (2, 0): 10.}
    assert schedule_passive_diffusion(q, resource='tracer_kg', volumes_m3=volumes,
        diffusivity_m2_s=1., interface_area_m2=1., center_spacing_m=1., duration_s=1.) == ()
    assert q.pending == []


def test_ledger_roundoff_tolerance_does_not_create_new_mass():
    q = RegionalFluxLedger()
    q.seed((0, 0), 'tracer_kg', 1.)
    q.plan((0, 0), (1, 0), 'tracer_kg', 1.+5e-11, 0, 'roundoff')
    q.catch_up(1)
    assert q.total('tracer_kg') == pytest.approx(1., abs=0)
    assert q.balances[(1, 0)]['tracer_kg'] == 1.
    assert q.balances[(0, 0)]['tracer_kg'] == 0.


def test_ledger_seed_overflow_and_recipient_overflow_roll_back():
    q = RegionalFluxLedger()
    q.seed((0, 0), 'tracer_kg', 1e308)
    before = q.to_dict()
    with pytest.raises(ValueError, match='overflow'):
        q.seed((0, 0), 'tracer_kg', 1e308)
    assert q.to_dict() == before
    q.seed((1, 0), 'tracer_kg', 1e308)
    q.plan((0, 0), (1, 0), 'tracer_kg', 1e308, 0, 'overflow')
    before = q.to_dict()
    with pytest.raises(ValueError, match='overflow'):
        q.catch_up(1)
    assert q.to_dict() == before


def test_zero_inventory_zero_transfer_from_unseeded_source_is_well_defined():
    q = RegionalFluxLedger()
    q.seed((3, 3), 'tracer_kg', 1.)
    q.plan((0, 0), (1, 0), 'tracer_kg', 0., 0, 'zero')
    q.catch_up(1)
    assert q.total('tracer_kg') == 1.
    assert q.balances[(0, 0)]['tracer_kg'] == 0.
    assert q.balances[(1, 0)]['tracer_kg'] == 0.