"""K01: every rigid contact path takes friction/restitution from one pair lookup."""
import numpy as np
import pytest

import math

from systema.m_matter.materials import (CATALOG, DEFAULT_RESTITUTION, FRICTION_PAIRS, RESTITUTION_PAIRS,
                               TILT_FRICTION_SOURCE, contact_coefficients, own_contact_values)
from systema.k_mechanics.mechanics import Body, Mechanics


def test_pair_lookup_is_symmetric_and_marks_provenance():
    for a in CATALOG:
        for b in CATALOG:
            ab, ba = contact_coefficients(a, b), contact_coefficients(b, a)
            assert ab == ba and 0 < ab.friction <= 2 and 0 <= ab.restitution < 1
            pair = frozenset((a, b))
            if pair in FRICTION_PAIRS:
                mu, band, source = FRICTION_PAIRS[pair]
                assert ab.friction_status == 'reference' and ab.friction_source == source and source
                assert ab.friction == mu and ab.friction_relative_uncertainty == band
            else:
                assert ab.friction_status == 'unsourced' and ab.friction_source is None
                assert ab.friction == min(own_contact_values(a)[0], own_contact_values(b)[0])
            if pair in RESTITUTION_PAIRS:
                e, band, source = RESTITUTION_PAIRS[pair]
                assert (ab.restitution, ab.restitution_relative_uncertainty, ab.restitution_source,
                        ab.restitution_status) == (e, band, source, 'reference')
            else:
                assert ab.restitution == min(own_contact_values(a)[1], own_contact_values(b)[1])
                assert ab.restitution_status == 'unsourced'
                assert ab.restitution_source is None
    assert contact_coefficients('oak', 'iron').friction == .49
    assert contact_coefficients('steel', 'steel').friction == .52
    with pytest.raises(ValueError):
        contact_coefficients('granite', 'unobtainium')


def test_rock_pairs_use_cited_tilt_angles_and_measured_granite_restitution():
    granite = contact_coefficients('granite', 'granite')
    low, high = math.tan(math.radians(22.5)), math.tan(math.radians(36.1))   # Rabat et al. 2022, Table 1
    assert granite.friction == pytest.approx((low + high)/2, rel=1e-12)
    assert granite.friction_source == TILT_FRICTION_SOURCE
    # every cited dry angle lies inside the stated band
    for degrees in (22.5, 31., 35., 28., 36.1, 30.):
        assert abs(math.tan(math.radians(degrees))/granite.friction - 1) <= granite.friction_relative_uncertainty + 1e-12
    assert (granite.restitution, granite.restitution_status) == (.83, 'reference')   # Durda et al. 2011
    assert contact_coefficients('granite', 'soil').restitution_status == 'unsourced'
    assert contact_coefficients('granite', 'basalt').friction_status == 'unsourced'   # no cross-rock data


def sliding_sphere_on_ground(ground_material, vz=1., vx=5.):
    mech = Mechanics(gravity=(0., 0., 0.), ground_material=ground_material)
    ball = Body('ball', (0., 0., .099), velocity=(vx, 0., -vz), radius=.1, mass=2., material='iron')
    mech.add(ball)
    mech.step(1e-4)
    return ball


@pytest.mark.parametrize('ground', ['oak', 'soil'])
def test_flat_ground_impact_uses_pair_restitution_and_friction(ground):
    pair = contact_coefficients('iron', ground)
    ball = sliding_sphere_on_ground(ground)
    # Normal: Newton restitution. Tangential: sliding Coulomb impulse mu*(1+e)*m*vz.
    assert ball.velocity[2] == pytest.approx(pair.restitution * 1., rel=1e-12)
    assert 5. - ball.velocity[0] == pytest.approx(pair.friction * (1 + pair.restitution) * 1., rel=1e-12)


def test_sphere_pair_impact_uses_pair_restitution():
    mech = Mechanics(gravity=(0., 0., 0.))
    a = Body('a', (0., 0., 5.), velocity=(1., 0., 0.), radius=.1, mass=1., material='glass')
    b = Body('b', (.199, 0., 5.), radius=.1, mass=1., material='glass')
    mech.add(a); mech.add(b)
    mech.step(1e-6)
    e = contact_coefficients('glass', 'glass').restitution
    assert a.velocity[0] == pytest.approx((1 - e) / 2, rel=1e-9)
    assert b.velocity[0] == pytest.approx((1 + e) / 2, rel=1e-9)
