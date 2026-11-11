"""Surface-water across live region tiles: head, gravity, conservation, replay."""
import math

import numpy as np
import pytest

from systema.f_fluids.fluids import SurfaceWater
from systema.w_world.surface_boundary_transport import exchange_surface_region_boundaries as exchange
from systema.units import G


def tile(water=0., bed=0., coeff=.1, shape=(1, 1)):
    return SurfaceWater(np.full(shape, water, dtype=float),
                        np.full(shape, bed, dtype=float), dx=1., flow_coeff=coeff)


def test_water_surface_gradient_moves_actual_owned_volume():
    a,b = tile(1.),tile(0.)
    report=exchange({(0,0):a,(1,0):b},duration_s=1.)
    expected=.1*math.sqrt(2.*G)
    assert report['transferred_m3'] == pytest.approx(expected)
    assert a.depth[0,0] == pytest.approx(1.-expected)
    assert b.depth[0,0] == pytest.approx(expected)
    assert a.volume_m3+b.volume_m3 == pytest.approx(1.)


def test_gravity_head_includes_terrain_not_just_depth():
    a,b=tile(.2,bed=1.),tile(.6,bed=0.)
    report=exchange({(0,0):a,(1,0):b},duration_s=1.)
    assert report['transferred_m3']>0.
    assert a.depth[0,0] < .2
    assert b.depth[0,0] > .6
    assert a.volume_m3+b.volume_m3 == pytest.approx(.8)


def test_equal_water_surface_height_is_equilibrium():
    a,b=tile(.6,bed=.4),tile(1.,bed=0.)
    report=exchange({(0,0):a,(1,0):b},duration_s=2.)
    assert report['active_faces']==0
    assert (a.depth[0,0],b.depth[0,0])==( .6,1.)


def test_donor_limited_steep_gradient_does_not_create_water():
    # A very small water inventory on a high bed can drain completely
    # without exceeding the bounded head CFL.
    a,b=tile(.001,bed=100.),tile(0.,bed=0.)
    report=exchange({(0,0):a,(1,0):b},duration_s=.001)
    assert report['donor_limited_faces'] == 1
    assert a.depth[0,0] == pytest.approx(0.,abs=1e-12)
    assert b.depth[0,0] == pytest.approx(.001)
    assert a.volume_m3+b.volume_m3 == pytest.approx(.001)
    assert report['unresolved_gravitational_dissipation_j'] >= 0.


def test_shared_face_addresses_real_two_dimensional_border_cells():
    a=SurfaceWater(np.array([[0.,0.],[1.,.5]]),np.zeros((2,2)),1.,.05)
    b=tile(0.,coeff=.05,shape=(2,2))
    report=exchange({(0,0):a,(1,0):b},duration_s=.1)
    assert report['active_faces']==2
    assert a.depth[1,0] < 1.
    assert a.depth[1,1] < .5
    assert np.allclose(a.depth[0],0.)
    assert np.all(b.depth[0]>0)
    assert np.all(b.depth[1]==0.)


def test_isolated_or_diagonal_cells_closed():
    a,b=tile(.5),tile(0.)
    report=exchange({(0,0):a,(1,1):b},duration_s=100.)
    assert report['active_faces']==0
    assert (a.depth[0,0],b.depth[0,0])==(.5,0.)


def test_insertion_order_does_not_change_flux_plan():
    keys=((1,1),(0,1),(2,1),(1,0),(1,2))
    def simulate(order):
        grids={k:tile(.4 if k==(1,1) else .1,coeff=.04) for k in order}
        report=exchange(grids,duration_s=.5)
        return {k:grids[k].depth.tolist() for k in sorted(grids)},report
    first=simulate(keys)
    second=simulate(keys[::-1])
    assert first==second


def test_snapshot_reconstruction_is_replayable():
    grids={(i,j):tile((1+i+2*j)/10.,coeff=.04) for i in range(3) for j in range(3)}
    restored={k:SurfaceWater(v.depth.copy(),v.terrain.copy(),v.dx,v.flow_coeff)
              for k,v in grids.items()}
    assert exchange(grids,duration_s=.4) == exchange(restored,duration_s=.4)
    assert {k:v.depth.tolist() for k,v in grids.items()} == {
        k:v.depth.tolist() for k,v in restored.items()}


@pytest.mark.parametrize('bad', [float('inf'),float('nan'),-1.,True,"wrong"])
def test_invalid_duration_leaves_both_owned_arrays_unchanged(bad):
    a,b=tile(1.),tile(0.)
    before=a.depth.copy(),b.depth.copy()
    with pytest.raises(ValueError):
        exchange({(0,0):a,(1,0):b},duration_s=bad)
    assert np.array_equal(a.depth,before[0])
    assert np.array_equal(b.depth,before[1])


def test_mismatched_geometry_and_invalid_other_tile_atomic():
    a=tile(1.,shape=(2,2))
    b=tile(0.,shape=(3,3))
    before=a.depth.copy(),b.depth.copy()
    with pytest.raises(ValueError,match='incompatible'):
        exchange({(0,0):a,(1,0):b},duration_s=1.)
    assert np.array_equal(a.depth,before[0]) and np.array_equal(b.depth,before[1])
    b=tile(0.,shape=(2,2))
    b.terrain[0,0]=float('nan')
    old=a.depth.copy()
    with pytest.raises(ValueError,match='invalid'):
        exchange({(0,0):a,(1,0):b},duration_s=1.)
    assert np.array_equal(a.depth,old)


def test_aliased_surface_owner_is_rejected():
    one=tile(1.)
    with pytest.raises(ValueError,match='cannot belong'):
        exchange({(0,0):one,(1,0):one},duration_s=1.)


def test_zero_flow_coefficient_no_flux():
    a,b=tile(1.,coeff=0.),tile(0.,coeff=.2)
    report=exchange({(0,0):a,(1,0):b},duration_s=10.)
    assert report['transferred_m3']==0.
    assert (a.depth[0,0],b.depth[0,0])==(1.,0.)


def test_many_region_steps_keep_closed_volume_positive():
    coords=[(i,j) for i in range(4) for j in range(4)]
    grids={c:tile(.5 if (c[0]+c[1])%2==0 else .0, coeff=.02)
           for c in coords}
    volume=sum(v.volume_m3 for v in grids.values())
    for _ in range(50):
        exchange(grids,duration_s=.02)
        assert sum(v.volume_m3 for v in grids.values()) == pytest.approx(volume, rel=2e-13)
        assert all(np.isfinite(v.depth).all() and (v.depth>=0.).all()
                   for v in grids.values())


def test_oversized_step_is_rejected_rather_than_increasing_water_potential():
    a,b=tile(1.),tile(.5)
    before=(a.depth.copy(),b.depth.copy())
    with pytest.raises(ValueError,match='CFL'):
        exchange({(0,0):a,(1,0):b},duration_s=5.)
    assert np.array_equal(a.depth,before[0])
    assert np.array_equal(b.depth,before[1])


def test_surface_gravitational_potential_decreases_on_closed_downhill_flow():
    a,b=tile(1.),tile(.5)
    r=exchange({(0,0):a,(1,0):b},duration_s=.5)
    assert r['potential_after_j'] < r['potential_before_j']
    assert r['unresolved_gravitational_dissipation_j']==pytest.approx(
        r['potential_before_j']-r['potential_after_j'])
    assert a.volume_m3+b.volume_m3 == pytest.approx(1.5)


def test_invalid_density_does_not_touch_any_water_owner():
    a,b=tile(1.),tile(0.)
    old=a.depth.copy(),b.depth.copy()
    for rho in (math.nan,math.inf,-1.,0.,True):
        with pytest.raises(ValueError,match='density'):
            exchange({(0,0):a,(1,0):b},duration_s=.1,density_kg_m3=rho)
        assert np.array_equal(a.depth,old[0]) and np.array_equal(b.depth,old[1])
