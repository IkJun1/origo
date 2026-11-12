import numpy as np
import pytest
from systema.f_fluids.mac_fluid import IncompressibleMAC3D


def test_passive_transport_closed_mass_and_positive():
    f = IncompressibleMAC3D((7, 6, 5), dx=0.2)
    f.u[1:-1] = 3.0
    f.v[:, 1:-1] = -2.0
    f.w[:, :, 1:-1] = 1.0
    a = np.zeros(f.shape)
    a[2, 2, 2] = 7.5
    after, steps = f.advect_density(a, 0.8)
    assert steps > 1
    assert np.isclose(after.sum(), a.sum(), rtol=1e-13)
    assert after.min() >= -1e-14
    assert not np.array_equal(after, a)
    assert np.count_nonzero(a) == 1 and a[2, 2, 2] == 7.5  # original unchanged


def test_passive_transport_zero_velocity_invariant():
    f = IncompressibleMAC3D((3, 4, 5))
    a = np.random.default_rng(5).random(f.shape)
    result, n = f.advect_density(a, 100)
    assert n == 1
    assert np.array_equal(result, a)


def test_passive_transport_rejects_bad_inputs():
    f = IncompressibleMAC3D((3, 3, 3))
    with pytest.raises(ValueError): f.advect_density(np.zeros((2, 2, 2)), 1)
    with pytest.raises(ValueError): f.advect_density(-np.ones(f.shape), 1)
    with pytest.raises(ValueError): f.advect_density(np.zeros(f.shape), 0)
    f.u[1, 1, 1] = np.nan
    with pytest.raises(ValueError): f.advect_density(np.zeros(f.shape), 1)


def test_passive_transport_composition_mass_independently():
    f = IncompressibleMAC3D((4, 4, 4), dx=.1)
    f.u[1:-1] = .2
    a = np.ones(f.shape)
    b = np.zeros(f.shape); b[0] = 2
    ra, _ = f.advect_density(a, .3)
    rb, _ = f.advect_density(b, .3)
    assert np.isclose(ra.sum(), a.sum())
    assert np.isclose(rb.sum(), b.sum())
    assert np.allclose(ra + rb, f.advect_density(a + b, .3)[0])
