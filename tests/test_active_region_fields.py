"""Three physical region owners commit atomically or all roll back."""
import math

import numpy as np
import pytest

from systema.w_world.active_region_fields import exchange_active_region_fields as exchange
from systema.g_ecology.ecohydrology import SoilWaterGrid
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.fluids import SurfaceWater
from systema.f_fluids.gas_transport import GasSpeciesField3D


def make_tiles():
    s={
        (0,0):SurfaceWater(np.array([[1.]]),np.array([[0.]]),1.,.1),
        (1,0):SurfaceWater(np.array([[0.]]),np.array([[0.]]),1.,.1),
    }
    w={
        (0,0):SoilWaterGrid(np.array([[.9]]),np.array([[1.]]),
                             atmospheric_water_m3=.5,hydraulic_diffusivity_m2_s=.1),
        (1,0):SoilWaterGrid(np.array([[.1]]),np.array([[1.]]),
                             atmospheric_water_m3=.2,hydraulic_diffusivity_m2_s=.1),
    }
    def heat(temp):
        arr=lambda v:np.full((1,1,2),v,dtype=float)
        return HeatField3D(arr(temp),arr(1.),arr(1.),arr(1.),1.)
    t={(0,0):heat(300.),(1,0):heat(200.)}
    return s,w,t


def snapshots(s,w,t):
    return {k:(s[k].depth.tolist(),w[k].to_dict(),t[k].to_dict()) for k in sorted(s)}


def test_all_three_domain_owners_change_once_and_conserve_water_and_energy():
    s,w,t=make_tiles()
    original={k:(s[k],w[k],t[k]) for k in s}
    r=exchange(s,w,t,duration_s=.1)
    assert r['water']['surface']['transferred_m3']>0.
    assert r['water']['soil']['transferred_m3']>0.
    assert r['heat']['energy_transferred_j'] == pytest.approx(20.)
    assert r['total_water_before_m3']==pytest.approx(2.7)
    assert r['total_water_after_m3']==pytest.approx(2.7)
    assert r['total_heat_before_j']==r['total_heat_after_j']==1000.
    assert t[(0,0)].temperature[0,0,0]==pytest.approx(290.)
    assert t[(1,0)].temperature[0,0,0]==pytest.approx(210.)
    assert all(s[k] is original[k][0] and w[k] is original[k][1] and
               t[k] is original[k][2] for k in s)


def test_heat_cfl_rejection_does_not_apply_successful_candidate_water():
    s,w,t=make_tiles()
    before=snapshots(s,w,t)
    with pytest.raises(ValueError,match='CFL'):
        exchange(s,w,t,duration_s=1.)
    assert snapshots(s,w,t)==before


def test_soil_cfl_rejection_does_not_apply_heat_or_surface():
    s,w,t=make_tiles()
    w[(0,0)].hydraulic_diffusivity_m2_s=15.
    w[(1,0)].hydraulic_diffusivity_m2_s=15.
    before=snapshots(s,w,t)
    with pytest.raises(ValueError,match='CFL'):
        exchange(s,w,t,duration_s=.1)
    assert snapshots(s,w,t)==before


def test_surface_invalid_geometry_rejects_every_domain():
    s,w,t=make_tiles()
    s[(1,0)].terrain[0,0]=math.nan
    before=snapshots(s,w,t)
    with pytest.raises(ValueError):
        exchange(s,w,t,duration_s=.1)
    assert snapshots(s,w,t)==before


def test_all_region_sets_and_shapes_must_match():
    s,w,t=make_tiles()
    with pytest.raises(ValueError,match='identical'):
        exchange(s,w,{(0,0):t[(0,0)]},duration_s=.1)
    t[(1,0)]=HeatField3D(
        np.full((2,1,2),200.),np.ones((2,1,2)),
        np.ones((2,1,2)),np.ones((2,1,2)),1.)
    with pytest.raises(ValueError,match='mismatch'):
        exchange(s,w,t,duration_s=.1)


def test_alias_across_distinct_regions_fails_before_mutation():
    s,w,t=make_tiles()
    before=snapshots(s,w,t)
    shared_heat={k:t[(0,0)] for k in t}
    with pytest.raises(ValueError,match='cannot inhabit'):
        exchange(s,w,shared_heat,duration_s=.1)
    assert snapshots(s,w,t)==before


def test_serialization_and_reverse_visit_order_yield_same_state():
    s,w,t=make_tiles()
    rs={k:SurfaceWater(v.depth.copy(),v.terrain.copy(),v.dx,v.flow_coeff)
        for k,v in reversed(list(s.items()))}
    rw={k:SoilWaterGrid.from_dict(v.to_dict())
        for k,v in reversed(list(w.items()))}
    rt={k:HeatField3D.from_dict(v.to_dict())
        for k,v in reversed(list(t.items()))}
    result_a=exchange(s,w,t,duration_s=.1)
    result_b=exchange(rs,rw,rt,duration_s=.1)
    assert result_a==result_b
    assert snapshots(s,w,t)==snapshots(rs,rw,rt)


def test_long_closed_run_remains_finite_bounded_and_conservative():
    s,w,t=make_tiles()
    initial_w=sum(s[k].volume_m3+w[k].stored_water_m3+
                  w[k].atmospheric_water_m3 for k in s)
    initial_e=sum(g.energy_j for g in t.values())
    for _ in range(100):
        exchange(s,w,t,duration_s=.01)
        total_w=sum(s[k].volume_m3+w[k].stored_water_m3+
                    w[k].atmospheric_water_m3 for k in s)
        assert total_w==pytest.approx(initial_w,rel=2e-12)
        assert sum(g.energy_j for g in t.values())==pytest.approx(initial_e,rel=2e-12)
        assert all((g.depth>=0).all() for g in s.values())
        assert all((g.water_m3>=0).all() and (g.water_m3<=g.capacity_m3).all()
                   for g in w.values())
        assert all(np.isfinite(g.temperature).all() and (g.temperature>0).all()
                   for g in t.values())


def _gas_ready_tiles():
    s,w,t=make_tiles()
    for key in s:
        s[key]=SurfaceWater(
            np.full((2,2),float(s[key].depth[0,0])),
            np.zeros((2,2)),1.,.1)
        w[key]=SoilWaterGrid(
            np.full((2,2),float(w[key].water_m3[0,0])),
            np.ones((2,2)),
            hydraulic_diffusivity_m2_s=.1,
            atmospheric_water_m3=w[key].atmospheric_water_m3)
        def field(temp):
            a=lambda v:np.full((2,2,2),v,dtype=float)
            return HeatField3D(a(temp),a(1.),a(1.),a(1.),1.)
        t[key]=field(300. if key==(0,0) else 200.)
    return s,w,t


def _gases():
    return {
        (0,0):GasSpeciesField3D((2,2,2),1.,.1,
                                {'O2':np.ones((2,2,2))}),
        (1,0):GasSpeciesField3D((2,2,2),1.,.1,
                                {'O2':np.zeros((2,2,2))}),
    }


def test_four_owner_transaction_moves_gas_and_conserves_water_heat_and_moles():
    s,w,t=_gas_ready_tiles()
    gases=_gases()
    originals={k:(s[k],w[k],t[k],gases[k]) for k in s}
    report=exchange(s,w,t,duration_s=.1,gas_grids=gases)
    assert report['gas']['active_faces']==4
    assert report['gas']['transported_moles']['O2']==pytest.approx(.04)
    assert gases[(0,0)].total_moles('O2')==pytest.approx(7.96)
    assert gases[(1,0)].total_moles('O2')==pytest.approx(.04)
    assert report['gas']['moles_before']==report['gas']['moles_after']
    assert report['total_water_before_m3']==pytest.approx(report['total_water_after_m3'])
    assert report['total_heat_before_j']==pytest.approx(report['total_heat_after_j'])
    assert all(s[k] is originals[k][0] and w[k] is originals[k][1]
               and t[k] is originals[k][2] and gases[k] is originals[k][3] for k in s)


def test_failed_gas_courant_leaves_world_water_heat_and_gas_untouched():
    s,w,t=_gas_ready_tiles()
    gases={
        (0,0):GasSpeciesField3D((2,2,2),1.,10.,
                                {'O2':np.ones((2,2,2))}),
        (1,0):GasSpeciesField3D((2,2,2),1.,10.,
                                {'O2':np.zeros((2,2,2))}),
    }
    before=snapshots(s,w,t)
    oldgas={k:g.to_dict() for k,g in gases.items()}
    with pytest.raises(ValueError,match='CFL'):
        exchange(s,w,t,duration_s=.1,gas_grids=gases)
    assert snapshots(s,w,t)==before
    assert {k:g.to_dict() for k,g in gases.items()}==oldgas


def test_four_owner_tiled_shape_and_duplicate_gas_must_be_rejected():
    s,w,t=_gas_ready_tiles()
    gas=_gases()
    with pytest.raises(ValueError,match='gas and heat'):
        gas[(1,0)]=GasSpeciesField3D((3,2,2),1.,.1)
        exchange(s,w,t,duration_s=.1,gas_grids=gas)
    gas=_gases()
    gas[(1,0)]=gas[(0,0)]
    with pytest.raises(ValueError,match='one gas owner'):
        exchange(s,w,t,duration_s=.1,gas_grids=gas)
