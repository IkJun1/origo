"""K01: every rigid contact path takes friction/restitution from one pair lookup."""
import numpy as np
import pytest

from systema.materials import (CATALOG, DEFAULT_RESTITUTION, FRICTION_PAIRS, FRICTION_SOURCE,
                               contact_coefficients)
from systema.mechanics import Body, Mechanics


def test_pair_lookup_is_symmetric_and_marks_provenance():
    for a in CATALOG:
        for b in CATALOG:
            ab, ba = contact_coefficients(a, b), contact_coefficients(b, a)
            assert ab == ba and 0 < ab.friction <= 2 and 0 <= ab.restitution < 1
            if frozenset((a, b)) in FRICTION_PAIRS:
                assert ab.friction_status == 'reference' and ab.friction_source == FRICTION_SOURCE
                assert ab.friction_relative_uncertainty == .2
            else:
                assert ab.friction_status == 'unsourced' and ab.friction_source is None
                assert ab.friction == min(CATALOG[a].friction, CATALOG[b].friction)
            assert ab.restitution == DEFAULT_RESTITUTION and ab.restitution_status == 'unsourced'
    assert contact_coefficients('oak', 'iron').friction == .49
    assert contact_coefficients('steel', 'steel').friction == .52
    with pytest.raises(ValueError):
        contact_coefficients('granite', 'unobtainium')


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
