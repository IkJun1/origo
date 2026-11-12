"""In-tile operators are real fluid/soil/heat/gas owners, not duplicate ledgers."""
import copy
import math

import numpy as np
import pytest

from systema.w_world.active_region_runtime import ActiveRegionFieldWorld
from systema.g_ecology.ecohydrology import SoilWaterGrid
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.fluids import SurfaceWater
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.w_world.local_region_fields import integrate_local_region_fields
from systema.w_world.region_residency import PagedRegionFieldWorld
from systema.w_world.world import World


def fields():
    surface={
        (0,0):SurfaceWater(np.array([[1.,0.],[0.,0.]]),
                           np.zeros((2,2)),1.,.05),
        (1,0):SurfaceWater(np.array([[0.,0.],[0.,.1]]),
                           np.zeros((2,2)),1.,.05),
    }
    soil={
        k:SoilWaterGrid(np.array([[.4,0.],[0.,.1]]),
                        np.ones((2,2)),infiltration_m_s=.002,
                        hydraulic_diffusivity_m2_s=.1)
        for k in surface
    }
    shape=(2,2,2)
    heat={
        k:HeatField3D(np.array([[[320.,320.],[320.,320.]],
                                 [[280.,280.],[280.,280.]]]),
                      np.ones(shape),np.ones(shape),
                      np.full(shape,.2),1.)
        for k in surface
    }
    gas={
        k:GasSpeciesField3D(shape,1.,.1,
                            {'O2':np.array([[[1.,1.],[1.,1.]],
                                            [[0.,0.],[0.,0.]]])})
        for k in surface
    }
    return surface,soil,heat,gas


def inventory(s,w,h,g):
    water=sum(s[k].volume_m3+w[k].stored_water_m3+
              w[k].atmospheric_water_m3 for k in s)
    energy=sum(h[k].energy_j for k in h)
    oxygen=sum(g[k].total_moles('O2') for k in g)
    return water,energy,oxygen


def snapshots(s,w,h,g):
    return {
        k:(s[k].depth.tolist(),w[k].to_dict(),h[k].to_dict(),g[k].to_dict())
        for k in sorted(s)
    }


def test_local_infiltration_lateral_gravity_conduction_and_gas_diffusion():
    s,w,h,g=fields()
    start=inventory(s,w,h,g)
    original={k:(s[k],w[k],h[k],g[k]) for k in s}
    initial_depth=float(s[(0,0)].depth[0,0])
    initial_temp=float(h[(0,0)].temperature[0,0,0])
    report=integrate_local_region_fields(s,w,h,duration_s=.05,gas=g)
    assert report['infiltrated_m3']>0.
    assert report['soil_diffusion_substeps']>=1
    assert report['heat_substeps']>=1
    assert report['gas_diffusion_substeps']>=1
    assert s[(0,0)].depth[0,0]<initial_depth
    assert h[(0,0)].temperature[0,0,0]<initial_temp
    assert g[(0,0)].concentrations['O2'][0,0,0]<1.
    assert inventory(s,w,h,g)==pytest.approx(start,rel=1e-12)
    assert report['potential_after_j']<report['potential_before_j']
    assert report['unresolved_gravity_dissipation_j']>0.
    assert all(s[k] is original[k][0] and
               w[k] is original[k][1] and
               h[k] is original[k][2] and
               g[k] is original[k][3] for k in s)


def test_local_field_exchange_order_does_not_affect_any_owner():
    s,w,h,g=fields()
    s2={k:SurfaceWater(v.depth.copy(),v.terrain.copy(),v.dx,v.flow_coeff)
        for k,v in reversed(list(s.items()))}
    w2={k:SoilWaterGrid.from_dict(v.to_dict())
        for k,v in reversed(list(w.items()))}
    h2={k:HeatField3D.from_dict(v.to_dict())
        for k,v in reversed(list(h.items()))}
    g2={k:GasSpeciesField3D.from_dict(v.to_dict())
        for k,v in reversed(list(g.items()))}
    a=integrate_local_region_fields(s,w,h,duration_s=.05,gas=g)
    b=integrate_local_region_fields(s2,w2,h2,duration_s=.05,gas=g2)
    assert a==b
    assert snapshots(s,w,h,g)==snapshots(s2,w2,h2,g2)


def test_bad_fields_and_time_reject_before_any_local_owner_commit():
    s,w,h,g=fields()
    before=snapshots(s,w,h,g)
    for bad in (-1.,math.nan,math.inf,True):
        with pytest.raises(ValueError):
            integrate_local_region_fields(s,w,h,duration_s=bad,gas=g)
        assert snapshots(s,w,h,g)==before
    s[(1,0)].terrain[0,0]=math.nan
    after_input=snapshots(s,w,h,g)
    with pytest.raises(ValueError,match='invalid surface'):
        integrate_local_region_fields(s,w,h,duration_s=.01,gas=g)
    assert snapshots(s,w,h,g)==after_input


def test_excessive_gas_diffusion_rolls_back_previously_staged_water_heat():
    s,w,h,g=fields()
    g[(1,0)].diffusion_m2_s=1e9
    before=snapshots(s,w,h,g)
    with pytest.raises(ValueError,match='excessive substeps'):
        integrate_local_region_fields(s,w,h,duration_s=.01,gas=g)
    assert snapshots(s,w,h,g)==before


def test_excessive_heat_substeps_roll_back_soil_and_water():
    s,w,h,g=fields()
    h[(1,0)].conductivity[:]=1e9
    before=snapshots(s,w,h,g)
    with pytest.raises(ValueError,match='thermal stability'):
        integrate_local_region_fields(s,w,h,duration_s=1.,gas=g)
    assert snapshots(s,w,h,g)==before


def test_invalid_geometry_and_aliasing_rejected_atomically():
    s,w,h,g=fields()
    before=snapshots(s,w,h,g)
    with pytest.raises(ValueError,match='gas owner'):
        gas={**g,(1,0):g[(0,0)]}
        integrate_local_region_fields(s,w,h,duration_s=.01,gas=gas)
    assert snapshots(s,w,h,g)==before
    with pytest.raises(ValueError,match='shape/pitch'):
        changed=dict(s)
        changed[(1,0)]=SurfaceWater(np.zeros((3,2)),np.zeros((3,2)),1.,.05)
        integrate_local_region_fields(changed,w,h,duration_s=.01,gas=g)
    assert snapshots(s,w,h,g)==before


def test_zero_elapsed_time_is_exact_identity():
    s,w,h,g=fields()
    before=snapshots(s,w,h,g)
    report=integrate_local_region_fields(s,w,h,duration_s=0.,gas=g)
    assert report['heat_substeps']==0
    assert report['soil_diffusion_substeps']==0
    assert snapshots(s,w,h,g)==before


def test_real_world_clock_with_strang_split_local_and_boundary_transport():
    s,w,h,g=fields()
    runtime=ActiveRegionFieldWorld(World(921),s,w,h,g)
    initial=inventory(s,w,h,g)
    report=runtime.advance(.05,local_transport=True)
    assert runtime.world.time==pytest.approx(.05)
    assert report['operator_split']=='local-half / region-face / local-half'
    assert len(report['local_half_steps'])==2
    assert all(x['infiltrated_m3']>0. for x in report['local_half_steps'])
    owners=(runtime.surface_tiles,runtime.soil_tiles,
            runtime.heat_tiles,runtime.gas_tiles)
    assert inventory(*owners)==pytest.approx(initial,rel=2e-12)


def test_world_local_transport_replay_and_full_rollback_after_bad_heat():
    s,w,h,g=fields()
    runtime=ActiveRegionFieldWorld(World(922),s,w,h,g)
    runtime.advance(.02,local_transport=True)
    resumed=ActiveRegionFieldWorld.from_dict(runtime.to_dict())
    assert runtime.advance(.02,local_transport=True)==resumed.advance(
        .02,local_transport=True)
    assert runtime.to_dict()==resumed.to_dict()
    runtime.heat_tiles[(1,0)].conductivity[:]=1e9
    prior=runtime.to_dict()
    with pytest.raises(ValueError,match='thermal stability'):
        runtime.advance(1.,local_transport=True)
    assert runtime.to_dict()==prior


def test_paged_runtime_exact_parity_when_internal_transport_is_enabled():
    s,w,h,g=fields()
    all_resident=ActiveRegionFieldWorld(World(923),s,w,h,g)
    pager=PagedRegionFieldWorld(
        ActiveRegionFieldWorld.from_dict(all_resident.to_dict()))
    pager.transition((1,0),'DORMANT')
    for _ in range(15):
        full_result=all_resident.advance(.025,local_transport=True)
        paged_result=pager.advance(.025,local_transport=True)
        assert full_result=={
            key:val for key,val in paged_result.items()
            if key not in ('global_closed_budget_before',
                           'global_closed_budget_after','residency')}
        assert pager.materialized_snapshot()==all_resident.to_dict()
    assert paged_result['residency']['physics_mode']==(
        'all-region-local-and-boundary-reference')


def test_prohibited_local_plus_culling_request_is_atomic():
    s,w,h,g=fields()
    pager=PagedRegionFieldWorld(ActiveRegionFieldWorld(World(924),s,w,h,g))
    pager.transition((1,0),'UNLOADED')
    old=pager.to_dict()
    with pytest.raises(ValueError,match='incompatible'):
        pager.advance(.025,cull_zero_flux=True,local_transport=True)
    assert pager.to_dict()==old
