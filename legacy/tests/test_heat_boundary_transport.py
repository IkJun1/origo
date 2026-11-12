"""Closed 3D heat flux between real, owned neighboring region fields."""
import math
import random

import numpy as np
import pytest

from systema.t_thermal.heat_field import HeatField3D
from systema.w_world.heat_boundary_transport import exchange_heat_region_boundaries as exchange


def heat(temp, *, density=1., cp=1., k=1., dx=1., shape=(1,1,1)):
    arr=lambda value: np.full(shape,value,dtype=float)
    return HeatField3D(arr(temp),arr(density),arr(cp),arr(k),dx)


def test_two_cubes_exchange_exact_equal_opposite_sensible_energy():
    a,b=heat(300.),heat(200.)
    report=exchange({(0,0):a,(1,0):b},duration_s=.1)
    assert report['energy_transferred_j'] == pytest.approx(10.)
    assert a.temperature[0,0,0] == pytest.approx(290.)
    assert b.temperature[0,0,0] == pytest.approx(210.)
    assert a.energy_j+b.energy_j == pytest.approx(500.)


def test_unequal_cell_heat_capacities_change_temperature_not_energy():
    a,b=heat(300.,density=2.),heat(200.,density=1.)
    report=exchange({(0,0):a,(1,0):b},duration_s=.1)
    assert report['energy_transferred_j'] == pytest.approx(10.)
    assert a.temperature[0,0,0] == pytest.approx(295.)
    assert b.temperature[0,0,0] == pytest.approx(210.)
    assert report['total_before_j'] == report['total_after_j'] == 800.


def test_harmonic_conductivity_is_symmetric():
    a,b=heat(300.,k=2.),heat(200.,k=6.)
    report=exchange({(0,0):a,(0,1):b},duration_s=.05)
    assert report['energy_transferred_j']==pytest.approx(15.)
    assert a.temperature[0,0,0]==pytest.approx(285.)
    assert b.temperature[0,0,0]==pytest.approx(215.)


def test_three_compartments_plan_simultaneously_in_any_visit_order():
    keys=((1,1),(0,1),(2,1))
    def once(order):
        grids={key:heat(400. if key==(1,1) else 300.) for key in order}
        report=exchange(grids,duration_s=.1)
        return {k:grids[k].temperature.tolist() for k in sorted(grids)},report
    first=once(keys)
    assert first==once(keys[::-1])
    assert first[0][(1,1)][0][0][0]==pytest.approx(380.)
    assert first[0][(0,1)][0][0][0]==pytest.approx(310.)
    assert first[0][(2,1)][0][0][0]==pytest.approx(310.)


def test_real_yz_cross_section_and_xy_boundary_cells():
    shape=(2,2,2)
    a=heat(300.,shape=shape)
    b=heat(200.,shape=shape)
    result=exchange({(0,0):a,(1,0):b},duration_s=.1)
    assert result['active_faces']==4
    assert np.array_equal(a.temperature[0,:,:],np.full((2,2),300.))
    assert np.allclose(a.temperature[1,:,:],290.)
    assert np.allclose(b.temperature[0,:,:],210.)
    assert np.array_equal(b.temperature[1,:,:],np.full((2,2),200.))
    assert a.energy_j+b.energy_j==pytest.approx(16.*250.)


def test_zero_duration_is_nonmutating_and_isolated_region_insulates():
    a,b=heat(310.),heat(200.)
    report=exchange({(0,0):a,(2,0):b},duration_s=10.)
    assert report['active_faces']==0
    assert (a.temperature[0,0,0],b.temperature[0,0,0])==(310.,200.)
    report=exchange({(0,0):a,(1,0):b},duration_s=0.)
    assert report['total_before_j']==report['total_after_j']
    assert (a.temperature[0,0,0],b.temperature[0,0,0])==(310.,200.)


def test_cfl_failure_is_transactional():
    a,b=heat(300.),heat(200.)
    before=(a.to_dict(),b.to_dict())
    with pytest.raises(ValueError,match='CFL'):
        exchange({(0,0):a,(1,0):b},duration_s=1.)
    assert (a.to_dict(),b.to_dict())==before


@pytest.mark.parametrize('bad',[math.nan,math.inf,-1.,True,'invalid'])
def test_invalid_time_is_rejected_without_state_changes(bad):
    a,b=heat(300.),heat(200.)
    before=(a.to_dict(),b.to_dict())
    with pytest.raises(ValueError):
        exchange({(0,0):a,(1,0):b},duration_s=bad)
    assert (a.to_dict(),b.to_dict())==before


def test_invalid_grid_or_shared_owner_rejected():
    a,b=heat(300.),heat(200.,dx=2.)
    before=a.to_dict()
    with pytest.raises(ValueError,match='incompatible'):
        exchange({(0,0):a,(1,0):b},duration_s=.1)
    assert a.to_dict()==before
    with pytest.raises(ValueError,match='duplicate'):
        exchange({(0,0):a,(1,0):a},duration_s=.1)
    assert a.to_dict()==before


def test_checkpoint_roundtrip_and_replay():
    a,b=heat(400.),heat(300.)
    saved={k:v.to_dict() for k,v in {(0,0):a,(1,0):b}.items()}
    restored={k:HeatField3D.from_dict(v) for k,v in saved.items()}
    r1=exchange({(0,0):a,(1,0):b},duration_s=.1)
    r2=exchange(restored,duration_s=.1)
    assert r1==r2
    assert a.to_dict()==restored[(0,0)].to_dict()
    assert b.to_dict()==restored[(1,0)].to_dict()


def test_random_closed_3d_cross_tile_heat_does_not_create_energy():
    rng=random.Random(525)
    fields={(i,j):heat(rng.uniform(260.,340.),k=.3)
            for i in range(3) for j in range(3)}
    total=math.fsum(f.energy_j for f in fields.values())
    for _ in range(100):
        exchange(fields,duration_s=.05)
        assert math.fsum(f.energy_j for f in fields.values())==pytest.approx(total,rel=2e-13)
        assert all(np.isfinite(f.temperature).all() and (f.temperature>0).all()
                   for f in fields.values())
