"""W03/F03/T01/F04: CFL-adaptive full coupled World time integration."""
import copy
import math

import numpy as np
import pytest

from systema.w_world.active_region_runtime import ActiveRegionFieldWorld
from systema.w_world.disk_region_store import DiskBackedRegionWorld
from systema.g_ecology.ecohydrology import SoilWaterGrid
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.fluids import SurfaceWater
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.k_mechanics.mechanics import Body
from systema.w_world.region_residency import PagedRegionFieldWorld
from systema.w_world.world import World


def make_world():
    surface,soil,heat,gas={},{},{},{}
    for i in range(2):
        key=(i,0)
        depth=np.zeros((2,2))
        depth[:]=1. if i==0 else .02
        surface[key]=SurfaceWater(depth,np.zeros((2,2)),1.,.38)
        soil[key]=SoilWaterGrid(
            np.full((2,2),.65 if i==0 else .1),
            np.ones((2,2)),
            infiltration_m_s=.003,
            hydraulic_diffusivity_m2_s=.13)
        shape=(2,2,2)
        make=lambda value:np.full(shape,value)
        heat[key]=HeatField3D(
            make(330. if i==0 else 260.),
            make(1.),make(2.),make(.5),1.)
        gas[key]=GasSpeciesField3D(
            shape,1.,.25,
            concentrations={'O2':make(1. if i==0 else .2),
                            'CO2':make(.2 if i==0 else 0.)})
    world=World(971)
    world.add_body(Body('moving',(10.,10.,10.),(1.,0.,0.)))
    return ActiveRegionFieldWorld(world,surface,soil,heat,gas)


def global_inventories(runtime):
    return dict(
        water=sum(runtime.surface_tiles[k].volume_m3+
                  runtime.soil_tiles[k].stored_water_m3+
                  runtime.soil_tiles[k].atmospheric_water_m3
                  for k in runtime.surface_tiles),
        heat=sum(h.energy_j for h in runtime.heat_tiles.values()),
        oxygen=sum(g.total_moles('O2') for g in runtime.gas_tiles.values()),
        carbon_dioxide=sum(g.total_moles('CO2')
                           for g in runtime.gas_tiles.values()))


def test_plain_step_reports_real_cfl_and_rolls_back_entire_world():
    sim=make_world()
    original=sim.to_dict()
    with pytest.raises(ValueError,match='CFL'):
        sim.advance(.5)
    assert sim.to_dict()==original


def test_adaptive_success_matches_explicit_manual_equal_substep_reference():
    runtime=make_world()
    initial=global_inventories(runtime)
    unmodified=runtime.to_dict()
    report=runtime.advance(.5,adaptive_boundary=True)
    detail=report['adaptive_boundary']
    n=detail['substeps']
    assert n>=2 and n<=128 and n&(n-1)==0
    assert detail['attempted_refinements']==int(math.log2(n))
    assert len(detail['boundary_reports'])==n
    assert detail['boundary_reports_scope']=='per-substep'
    totals=detail['integrated_absolute_flux']
    assert totals['surface_water_m3']==pytest.approx(
        sum(x['water']['surface']['transferred_m3']
            for x in detail['boundary_reports']))
    assert totals['soil_water_m3']==pytest.approx(
        sum(x['water']['soil']['transferred_m3']
            for x in detail['boundary_reports']))
    assert totals['sensible_heat_j']==pytest.approx(
        sum(x['heat']['energy_transferred_j']
            for x in detail['boundary_reports']))
    assert totals['gas_species_moles']['O2']==pytest.approx(
        sum(x['gas']['transported_moles']['O2']
            for x in detail['boundary_reports']))
    assert report['world_time_before_s']==0.
    assert report['world_time_after_s']==pytest.approx(.5)
    assert global_inventories(runtime)==pytest.approx(initial,rel=1e-11)
    assert any(np.any(runtime.surface_tiles[k].depth!=
                      np.array(unmodified['active_tiles'][i]['surface']['depth']))
               for i,k in enumerate(sorted(runtime.surface_tiles)))
    independent=ActiveRegionFieldWorld.from_dict(unmodified)
    for i in range(n):
        h=.5/n if i<n-1 else .5-(n-1)*(.5/n)
        independent.advance(h)
    assert independent.to_dict()==runtime.to_dict()


def test_adaptive_with_local_infiltration_and_diffusion_is_replayable():
    runtime=make_world()
    before=global_inventories(runtime)
    result=runtime.advance(.5,local_transport=True,adaptive_boundary=True)
    assert result['adaptive_boundary']['substeps']>=2
    assert result['operator_split']=='local-half / region-face / local-half'
    assert runtime.world.time==pytest.approx(.5)
    assert global_inventories(runtime)==pytest.approx(before,rel=3e-11)
    duplicate=ActiveRegionFieldWorld.from_dict(runtime.to_dict())
    report1=runtime.advance(.12,local_transport=True,adaptive_boundary=True)
    report2=duplicate.advance(.12,local_transport=True,adaptive_boundary=True)
    assert report1==report2
    assert runtime.to_dict()==duplicate.to_dict()


def test_too_small_cfl_budget_rejects_without_partial_commit():
    runtime=make_world()
    before=runtime.to_dict()
    with pytest.raises(ValueError,match='CFL'):
        runtime.advance(.5,adaptive_boundary=True,max_boundary_substeps=1)
    assert runtime.to_dict()==before
    for budget in (0,4097,1.4,True):
        with pytest.raises(ValueError,match='budget'):
            runtime.advance(.5,adaptive_boundary=True,
                            max_boundary_substeps=budget)
        assert runtime.to_dict()==before


def test_invalid_dt_and_transport_switches_are_atomic():
    runtime=make_world()
    before=runtime.to_dict()
    for seconds in (math.inf,math.nan,-.01,True,'bad'):
        with pytest.raises((ValueError,TypeError)):
            runtime.advance(seconds,adaptive_boundary=True)
        assert runtime.to_dict()==before
    for enabled in (1,None,'true'):
        with pytest.raises(ValueError,match='switches'):
            runtime.advance(.1,adaptive_boundary=enabled)
        assert runtime.to_dict()==before


def test_adaptive_is_invariant_to_registration_order():
    runtime=make_world()
    copy1=ActiveRegionFieldWorld.from_dict(runtime.to_dict())
    copy2=ActiveRegionFieldWorld.from_dict(runtime.to_dict())
    for field in ('surface_tiles','soil_tiles','heat_tiles','gas_tiles'):
        owner=getattr(copy2,field)
        setattr(copy2,field,dict(reversed(list(owner.items()))))
    a=copy1.advance(.5,local_transport=True,adaptive_boundary=True)
    b=copy2.advance(.5,local_transport=True,adaptive_boundary=True)
    assert a==b
    assert copy1.to_dict()==copy2.to_dict()


def test_paged_dormant_adaptive_matches_full_world_including_replay():
    original=make_world()
    pager=PagedRegionFieldWorld(ActiveRegionFieldWorld.from_dict(original.to_dict()))
    pager.transition((1,0),'DORMANT')
    result=pager.advance(.5,adaptive_boundary=True,local_transport=True)
    full=original.advance(.5,adaptive_boundary=True,local_transport=True)
    assert result['adaptive_boundary']==full['adaptive_boundary']
    assert pager.materialized_snapshot()==original.to_dict()
    assert pager.modes[(1,0)]=='DORMANT'
    assert pager.runtime.world.time==pytest.approx(.5)


def test_adaptive_and_zero_flux_culling_are_explicitly_incompatible():
    pager=PagedRegionFieldWorld(make_world())
    before=pager.to_dict()
    with pytest.raises(ValueError,match='incompatible'):
        pager.advance(.5,cull_zero_flux=True,adaptive_boundary=True)
    assert pager.to_dict()==before


def test_disk_checkpoint_adaptive_atomic_and_same_as_all_resident(tmp_path):
    reference=make_world()
    pager=PagedRegionFieldWorld(
        ActiveRegionFieldWorld.from_dict(reference.to_dict()))
    pager.transition((1,0),'UNLOADED')
    store=DiskBackedRegionWorld.create(tmp_path/'adaptive-world',pager)
    initial_manifest=store.manifest_path.read_bytes()
    with pytest.raises(ValueError,match='CFL'):
        store.advance(.5,adaptive_boundary=True,max_boundary_substeps=1)
    assert store.manifest_path.read_bytes()==initial_manifest
    output=store.advance(.5,adaptive_boundary=True,local_transport=True)
    reference.advance(.5,adaptive_boundary=True,local_transport=True)
    assert output['adaptive_boundary']['substeps']>=2
    assert store.materialized_snapshot()==reference.to_dict()
    assert DiskBackedRegionWorld.load(store.root).materialized_snapshot()==reference.to_dict()
