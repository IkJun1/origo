"""W02 reference: paging may NEVER alter physical state or simulated elapsed time."""
import copy
import math

import numpy as np
import pytest

from systema.w_world.active_region_runtime import ActiveRegionFieldWorld
from systema.g_ecology.ecohydrology import SoilWaterGrid
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.fluids import SurfaceWater
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.w_world.region_residency import PagedRegionFieldWorld
from systema.w_world.world import World


def make_runtime(*, gas=True, size=(3,2)):
    world=World(816)
    surface={}
    soil={}
    heat={}
    gases={}
    for x in range(size[0]):
        for y in range(size[1]):
            key=(x,y)
            water=.17+.09*x+.035*y
            surface[key]=SurfaceWater(
                np.full((2,2),water),np.zeros((2,2)),1.,.04)
            soil[key]=SoilWaterGrid(
                np.full((2,2),.2+.08*x+.04*y),
                np.ones((2,2)),hydraulic_diffusivity_m2_s=.08)
            v=lambda n:np.full((2,2,2),n,dtype=float)
            heat[key]=HeatField3D(v(290.+15*x+2*y),v(2.),v(3.),v(.7),1.)
            gases[key]=GasSpeciesField3D(
                (2,2,2),1.,.08,
                {'O2':v(.1+.04*x+.01*y),'CO2':v(.03+.005*y)})
    return ActiveRegionFieldWorld(
        world,surface,soil,heat,gases if gas else None)


def test_four_explicit_residency_states_preserve_full_materialized_snapshot():
    original=make_runtime()
    pager=PagedRegionFieldWorld(
        ActiveRegionFieldWorld.from_dict(original.to_dict()))
    pager.transition((0,0),'BACKGROUND')
    pager.transition((1,0),'DORMANT')
    pager.transition((2,1),'UNLOADED')
    assert pager.modes[(0,0)]=='BACKGROUND'
    assert pager.modes[(1,0)]=='DORMANT'
    assert pager.modes[(2,1)]=='UNLOADED'
    assert set(pager.runtime.surface_tiles)==set(original.surface_tiles)-{(1,0),(2,1)}
    assert pager.materialized_snapshot()==original.to_dict()
    pager.transition((2,1),'ACTIVE')
    pager.transition((1,0),'BACKGROUND')
    assert pager.materialized_snapshot()==original.to_dict()
    assert not pager.archives


def test_paged_and_nonpaged_fields_remain_bitwise_identical_after_25_steps():
    full=make_runtime()
    paged=PagedRegionFieldWorld(
        ActiveRegionFieldWorld.from_dict(full.to_dict()))
    paged.transition((1,0),'DORMANT')
    paged.transition((2,0),'UNLOADED')
    paged.transition((0,1),'BACKGROUND')
    paged.transition((2,1),'DORMANT')
    for _ in range(25):
        reference=full.advance(.025)
        report=paged.advance(.025)
        assert report['boundary']==reference['boundary']
        assert report['world_time_after_s']==reference['world_time_after_s']
        assert paged.materialized_snapshot()==full.to_dict()
    assert paged.modes[(2,0)]=='UNLOADED'
    assert paged.modes[(0,1)]=='BACKGROUND'
    assert paged.runtime.world.time==pytest.approx(.625)


def test_repeated_wake_and_hibernate_in_different_order_does_not_change_flux():
    ref=make_runtime()
    one=PagedRegionFieldWorld(
        ActiveRegionFieldWorld.from_dict(ref.to_dict()))
    two=PagedRegionFieldWorld(
        ActiveRegionFieldWorld.from_dict(ref.to_dict()))
    keys=[(0,0),(1,0),(1,1),(2,0),(2,1)]
    for key in keys:
        one.transition(key,'DORMANT')
    for key in reversed(keys):
        two.transition(key,'UNLOADED')
    for index in range(12):
        one.advance(.04)
        two.advance(.04)
        if index % 3 == 0:
            one.transition((2,1),'ACTIVE')
            one.transition((2,1),'DORMANT')
            two.transition((0,0),'ACTIVE')
            two.transition((0,0),'UNLOADED')
    assert one.materialized_snapshot()==two.materialized_snapshot()
    assert one.runtime.world.time==pytest.approx(.48)


def test_absent_changing_neighbors_cannot_be_silently_frozen():
    full=make_runtime(size=(2,1))
    pager=PagedRegionFieldWorld(
        ActiveRegionFieldWorld.from_dict(full.to_dict()))
    pager.transition((1,0),'UNLOADED')
    archived_start=pager.archives[(1,0)]['sha256']
    assert (1,0) not in pager.runtime.heat_tiles
    full.advance(.02)
    pager.advance(.02)
    assert pager.archives[(1,0)]['sha256']!=archived_start
    assert pager.materialized_snapshot()==full.to_dict()


def test_pager_snapshot_roundtrip_and_continuation(tmp_path):
    p=PagedRegionFieldWorld(make_runtime())
    p.transition((0,0),'DORMANT')
    p.transition((2,1),'UNLOADED')
    p.transition((0,1),'BACKGROUND')
    p.advance(.04)
    file=tmp_path/'all-regions.json'
    assert p.save(file)==str(file)
    loaded=PagedRegionFieldWorld.load(file)
    assert loaded.to_dict()==p.to_dict()
    assert loaded.materialized_snapshot()==p.materialized_snapshot()
    for _ in range(8):
        assert loaded.advance(.04)==p.advance(.04)
    assert loaded.to_dict()==p.to_dict()
    assert not file.with_suffix('.json.tmp').exists()


def test_corrupted_archive_checksum_is_rejected_before_any_physics():
    pager=PagedRegionFieldWorld(make_runtime())
    pager.transition((1,0),'UNLOADED')
    snapshot=pager.to_dict()
    snapshot['archived_tiles'][0]['archive']['sha256']='f'*64
    with pytest.raises(ValueError,match='corrupted'):
        PagedRegionFieldWorld.from_dict(snapshot)
    assert pager.runtime.world.time==0.


def test_stale_archive_epoch_cannot_resume_at_new_world_time():
    pager=PagedRegionFieldWorld(make_runtime())
    pager.transition((1,0),'DORMANT')
    doc=pager.to_dict()
    doc['archived_tiles'][0]['archive']['epoch_s']=1.
    with pytest.raises(ValueError,match='stale'):
        PagedRegionFieldWorld.from_dict(doc)


def test_failed_cfl_rolls_back_world_paging_and_all_owner_states():
    pager=PagedRegionFieldWorld(make_runtime())
    pager.transition((1,0),'UNLOADED')
    pager.transition((2,1),'DORMANT')
    initial=pager.to_dict()
    with pytest.raises(ValueError,match='CFL'):
        pager.advance(10.)
    assert pager.to_dict()==initial


@pytest.mark.parametrize('bad',[math.nan,math.inf,-1.,True])
def test_bad_world_timestep_is_atomic(bad):
    pager=PagedRegionFieldWorld(make_runtime())
    pager.transition((1,0),'UNLOADED')
    initial=pager.to_dict()
    with pytest.raises(ValueError):
        pager.advance(bad)
    assert pager.to_dict()==initial


def test_empty_resident_set_is_disallowed_as_unimplemented_out_of_core_mode():
    pager=PagedRegionFieldWorld(make_runtime(size=(2,1)))
    pager.transition((0,0),'DORMANT')
    prior=pager.to_dict()
    with pytest.raises(ValueError,match='at least one resident'):
        pager.transition((1,0),'UNLOADED')
    assert pager.to_dict()==prior


def test_unknown_region_or_mode_is_never_implicitly_initialized():
    pager=PagedRegionFieldWorld(make_runtime())
    prior=pager.to_dict()
    with pytest.raises(ValueError,match='unknown region'):
        pager.transition((51,51),'ACTIVE')
    with pytest.raises(ValueError,match='invalid region residency'):
        pager.transition((0,0),'SLEEP')
    with pytest.raises(ValueError,match='region key'):
        pager.transition((True,0),'BACKGROUND')
    assert pager.to_dict()==prior


def test_legacy_no_gas_runtime_pages_and_replays():
    a=make_runtime(gas=False)
    b=PagedRegionFieldWorld(ActiveRegionFieldWorld.from_dict(a.to_dict()))
    b.transition((2,0),'DORMANT')
    b.transition((1,1),'UNLOADED')
    for _ in range(5):
        a.advance(.02)
        b.advance(.02)
    assert b.materialized_snapshot()==a.to_dict()
    assert b.to_dict()['runtime']['version']==1


def test_paged_compressed_owners_are_not_resident_numpy_arrays():
    pager=PagedRegionFieldWorld(make_runtime())
    pager.transition((1,0),'DORMANT')
    pager.transition((1,1),'UNLOADED')
    report=pager.advance(.02)
    assert report['residency']['active']==4
    assert report['residency']['dormant']==1
    assert report['residency']['unloaded']==1
    assert report['residency']['paged_raw_tile_bytes']>0
    assert report['residency']['paged_compressed_bytes']>0
    assert report['residency']['physics_mode']=='all-region-exact-step-reference'
    for key in ((1,0),(1,1)):
        assert key not in pager.runtime.surface_tiles
        assert key not in pager.runtime.soil_tiles
        assert key not in pager.runtime.heat_tiles
        assert key not in pager.runtime.gas_tiles



def uniform_reference(size=(3,1)):
    """Closed fields with uniform per-cell potentials across all regions."""
    runtime=make_runtime(size=size)
    for key in runtime.surface_tiles:
        runtime.surface_tiles[key].depth[:]=.2
        runtime.surface_tiles[key].terrain[:]=0.
        runtime.soil_tiles[key].water_m3[:]=.3
        runtime.heat_tiles[key].temperature[:]=300.
        runtime.gas_tiles[key].concentrations['O2'][:]=.1
        runtime.gas_tiles[key].concentrations['CO2'][:]=.03
    return runtime


def test_optional_culling_skips_only_proven_zero_flux_archived_region():
    all_resident=uniform_reference(size=(2,1))
    pager=PagedRegionFieldWorld(
        ActiveRegionFieldWorld.from_dict(all_resident.to_dict()))
    pager.transition((1,0),'DORMANT')
    initial=pager.archives[(1,0)]['sha256']
    result=pager.advance(.02,cull_zero_flux=True)
    all_resident.advance(.02)
    assert result['residency']['zero_flux_culled_tiles']==1
    assert result['residency']['physics_mode']=='proven-zero-face-flux-culling'
    assert result['residency']['boundary_report_scope']=='materialized-region-subset'
    assert result['global_closed_budget_before']==result['global_closed_budget_after']
    assert pager.archives[(1,0)]['sha256']==initial
    assert pager.archives[(1,0)]['epoch_s']==pytest.approx(.02)
    assert pager.materialized_snapshot()==all_resident.to_dict()


def test_zero_flux_at_start_can_become_nonzero_on_next_world_tick():
    reference=uniform_reference(size=(2,2))
    # (0,0) is archived. (1,1) drives flow into active (1,0)
    # along the Y interface. Those cells overlap (1,0)'s LEFT
    # X interface toward (0,0), so a new flux can arise next tick.
    # A straight 3-tile line cannot test this: without local PDE
    # transport, its left/right cells are separate.
    reference.surface_tiles[(1,1)].depth[:]=.4
    reference.soil_tiles[(1,1)].water_m3[:]=.7
    reference.heat_tiles[(1,1)].temperature[:]=350.
    reference.gas_tiles[(1,1)].concentrations['O2'][:]=.3
    pager=PagedRegionFieldWorld(
        ActiveRegionFieldWorld.from_dict(reference.to_dict()))
    pager.transition((0,0),'UNLOADED')
    first=pager.advance(.02,cull_zero_flux=True)
    reference.advance(.02)
    assert first['residency']['zero_flux_culled_tiles']==1
    assert pager.materialized_snapshot()==reference.to_dict()
    second=pager.advance(.02,cull_zero_flux=True)
    reference.advance(.02)
    assert second['residency']['zero_flux_culled_tiles']==0
    assert pager.materialized_snapshot()==reference.to_dict()


def test_nonzero_heat_gradient_cannot_be_culled_even_when_water_equal():
    reference=uniform_reference(size=(2,1))
    reference.heat_tiles[(1,0)].temperature[:]=315.
    pager=PagedRegionFieldWorld(
        ActiveRegionFieldWorld.from_dict(reference.to_dict()))
    pager.transition((1,0),'DORMANT')
    report=pager.advance(.02,cull_zero_flux=True)
    reference.advance(.02)
    assert report['residency']['zero_flux_culled_tiles']==0
    assert pager.materialized_snapshot()==reference.to_dict()


def test_nonzero_gas_gradient_cannot_be_culled_even_when_heat_equal():
    reference=uniform_reference(size=(2,1))
    reference.gas_tiles[(1,0)].concentrations['CO2'][:]=.1
    pager=PagedRegionFieldWorld(
        ActiveRegionFieldWorld.from_dict(reference.to_dict()))
    pager.transition((1,0),'UNLOADED')
    report=pager.advance(.02,cull_zero_flux=True)
    reference.advance(.02)
    assert report['residency']['zero_flux_culled_tiles']==0
    assert pager.materialized_snapshot()==reference.to_dict()


def test_conservative_stability_preflight_does_not_skip_zero_gradient_cfl_error():
    reference=uniform_reference(size=(2,1))
    for soil in reference.soil_tiles.values():
        soil.hydraulic_diffusivity_m2_s=100.
    pager=PagedRegionFieldWorld(
        ActiveRegionFieldWorld.from_dict(reference.to_dict()))
    pager.transition((1,0),'DORMANT')
    prior=pager.to_dict()
    with pytest.raises(ValueError,match='CFL'):
        pager.advance(1.,cull_zero_flux=True)
    assert pager.to_dict()==prior


def test_zero_culling_rejects_nonsensical_option_atomically():
    pager=PagedRegionFieldWorld(uniform_reference(size=(2,1)))
    pager.transition((1,0),'UNLOADED')
    before=pager.to_dict()
    with pytest.raises(ValueError,match='must be bool'):
        pager.advance(.02,cull_zero_flux='yes')
    assert pager.to_dict()==before


def test_zero_flux_culling_checkpoint_replay_and_50_ticks(tmp_path):
    reference=uniform_reference(size=(3,2))
    pager=PagedRegionFieldWorld(
        ActiveRegionFieldWorld.from_dict(reference.to_dict()))
    for key in ((0,0),(0,1),(1,0),(2,0)):
        pager.transition(key,'DORMANT')
    for _ in range(50):
        pager.advance(.025,cull_zero_flux=True)
        reference.advance(.025)
        assert pager.materialized_snapshot()==reference.to_dict()
    path=tmp_path/'cull-save.json'
    pager.save(path)
    restored=PagedRegionFieldWorld.load(path)
    assert restored.to_dict()==pager.to_dict()
    assert restored.advance(.025,cull_zero_flux=True)==pager.advance(
        .025,cull_zero_flux=True)
    assert restored.to_dict()==pager.to_dict()



def test_focus_policy_uses_real_128m_world_coordinates_and_preserves_owner_bytes():
    from systema.w_world.world import REGION_SIZE
    original=make_runtime(size=(4,3))
    pager=PagedRegionFieldWorld(
        ActiveRegionFieldWorld.from_dict(original.to_dict()))
    before=pager.materialized_snapshot()
    report=pager.set_focus_residency(
        [(1.,1.,1.)],
        active_radius_chunks=0,
        background_radius_chunks=1,
        dormant_radius_chunks=2)
    assert report['world_time_s']==0.
    assert pager.modes[(0,0)]=='ACTIVE'
    assert pager.modes[(1,0)]=='BACKGROUND'
    assert pager.modes[(2,2)]=='DORMANT'
    assert pager.modes[(3,2)]=='UNLOADED'
    assert pager.materialized_snapshot()==before
    report=pager.set_focus_residency(
        [(3*REGION_SIZE+1.,2*REGION_SIZE+1.,3.)],
        active_radius_chunks=0,
        background_radius_chunks=1,
        dormant_radius_chunks=2)
    assert pager.modes[(3,2)]=='ACTIVE'
    assert pager.modes[(0,0)]=='UNLOADED'
    assert report['observer_region_centers']==[[3,2]]
    assert pager.materialized_snapshot()==before


def test_physical_body_position_protects_occupied_region_from_unload():
    from systema.k_mechanics.mechanics import Body
    from systema.w_world.world import REGION_SIZE
    runtime=make_runtime(size=(3,2))
    runtime.world.add_body(
        Body('free-body',(2*REGION_SIZE+1.,1*REGION_SIZE+1.,4.)))
    pager=PagedRegionFieldWorld(runtime)
    report=pager.set_focus_residency(
        [(1.,1.,2.)],
        active_radius_chunks=0,
        background_radius_chunks=0,
        dormant_radius_chunks=0)
    assert pager.modes[(0,0)]=='ACTIVE'
    assert pager.modes[(2,1)]=='ACTIVE'
    assert report['protected_body_regions']==[[2,1]]
    assert pager.runtime.world.time==0.


def test_focus_change_across_time_preserves_reference_physics_and_replay():
    from systema.w_world.world import REGION_SIZE
    reference=make_runtime(size=(4,3))
    pager=PagedRegionFieldWorld(
        ActiveRegionFieldWorld.from_dict(reference.to_dict()))
    for tick in range(12):
        focus=(0,0) if tick%2==0 else (3,2)
        pager.set_focus_residency(
            [(focus[0]*REGION_SIZE+1.,focus[1]*REGION_SIZE+1.,1.)],
            active_radius_chunks=0,
            background_radius_chunks=1,
            dormant_radius_chunks=1)
        pager.advance(.02)
        reference.advance(.02)
        assert pager.materialized_snapshot()==reference.to_dict()
    assert pager.runtime.world.time==pytest.approx(.24)


def test_invalid_focus_or_radius_does_not_create_region_or_move_clock():
    pager=PagedRegionFieldWorld(make_runtime(size=(2,2)))
    before=pager.to_dict()
    for args,kwargs in [
        ([],{}),
        ([(1.,2.)],{}),
        ([(math.nan,1.,1.)],{}),
        ([(1e9,1.,1.)],{}),
        ([(51*128.+1.,51*128.+1.,1.)],{}),
        ([(1.,1.,1.)],{'active_radius_chunks':2,'background_radius_chunks':1}),
        ([(1.,1.,1.)],{'dormant_radius_chunks':True}),
    ]:
        with pytest.raises(ValueError):
            pager.set_focus_residency(args,**kwargs)
        assert pager.to_dict()==before



def test_manual_unload_of_region_with_live_physics_body_is_rejected():
    from systema.k_mechanics.mechanics import Body
    from systema.w_world.world import REGION_SIZE
    runtime=make_runtime(size=(2,1))
    runtime.world.add_body(
        Body('region-actor',(REGION_SIZE+1.,2.,10.)))
    pager=PagedRegionFieldWorld(runtime)
    initial=pager.to_dict()
    with pytest.raises(ValueError,match='occupied physical body'):
        pager.transition((1,0),'DORMANT')
    with pytest.raises(ValueError,match='occupied physical body'):
        pager.transition((1,0),'UNLOADED')
    assert pager.to_dict()==initial


def test_moving_body_crosses_into_archived_region_and_promotes_it_to_active():
    from systema.k_mechanics.mechanics import Body
    from systema.w_world.world import REGION_SIZE
    runtime=make_runtime(size=(2,1))
    runtime.world.add_body(
        Body('moving-probe',(REGION_SIZE-.3,1.,10.),
             (20.,0.,0.)))
    reference=ActiveRegionFieldWorld.from_dict(runtime.to_dict())
    pager=PagedRegionFieldWorld(runtime)
    pager.transition((1,0),'UNLOADED')
    assert pager.modes[(1,0)]=='UNLOADED'
    report=pager.advance(.05)
    reference.advance(.05)
    body=pager.runtime.world.mechanics.bodies['moving-probe']
    assert body.position[0]>REGION_SIZE
    assert report['residency']['body_protected_regions']==[[1,0]]
    assert pager.modes[(1,0)]=='ACTIVE'
    assert (1,0) not in pager.archives
    assert pager.materialized_snapshot()==reference.to_dict()


def test_body_in_legacy_archived_tile_must_be_awakened_before_culling():
    from systema.k_mechanics.mechanics import Body
    from systema.w_world.world import REGION_SIZE
    reference=uniform_reference(size=(2,1))
    pager=PagedRegionFieldWorld(
        ActiveRegionFieldWorld.from_dict(reference.to_dict()))
    pager.transition((1,0),'UNLOADED')
    body=Body('late-body',(REGION_SIZE+1.,1.,10.))
    reference.world.add_body(body)
    pager.runtime.world.add_body(
        Body('late-body',(REGION_SIZE+1.,1.,10.)))
    report=pager.advance(.02,cull_zero_flux=True)
    reference.advance(.02)
    assert report['residency']['body_protected_regions']==[[1,0]]
    assert report['residency']['zero_flux_culled_tiles']==0
    assert pager.modes[(1,0)]=='ACTIVE'
    assert pager.materialized_snapshot()==reference.to_dict()
