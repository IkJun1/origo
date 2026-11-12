"""Active regional fields now share actual World.time and one saved state."""
import math

import numpy as np
import pytest

from systema.w_world.active_region_runtime import ActiveRegionFieldWorld
from systema.g_ecology.ecohydrology import SoilWaterGrid
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.fluids import SurfaceWater
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.k_mechanics.mechanics import Body
from systema.w_world.world import World


def make(seed=80, add_body=False):
    world=World(seed)
    if add_body:
        world.add_body(Body('ball',(0,0,2)))
    surface={
        (0,0): SurfaceWater([[1.]],[[0.]],1.,.1),
        (1,0): SurfaceWater([[0.]],[[0.]],1.,.1),
    }
    soil={
        (0,0): SoilWaterGrid([[.7]],[[1.]],hydraulic_diffusivity_m2_s=.1),
        (1,0): SoilWaterGrid([[.2]],[[1.]],hydraulic_diffusivity_m2_s=.1),
    }
    def hf(temp):
        arr=lambda x: np.full((1,1,2),x,dtype=float)
        return HeatField3D(arr(temp),arr(1.),arr(1.),arr(.1),1.)
    heat={(0,0):hf(300.),(1,0):hf(200.)}
    return ActiveRegionFieldWorld(world,surface,soil,heat)


def test_world_clock_and_all_active_owners_advance_together():
    runtime=make()
    before=runtime.to_dict()
    result=runtime.advance(.1)
    assert before['world']['time']==0.
    assert result['world_time_before_s']==0.
    assert result['world_time_after_s']==pytest.approx(.1)
    assert runtime.world.time==pytest.approx(.1)
    assert runtime.surface_tiles[(0,0)].depth[0,0]<1.
    assert runtime.soil_tiles[(0,0)].water_m3[0,0]<.7
    assert runtime.heat_tiles[(0,0)].temperature[0,0,0]<300.
    assert result['boundary']['total_water_before_m3']==pytest.approx(
        result['boundary']['total_water_after_m3'])
    assert result['boundary']['total_heat_before_j']==pytest.approx(
        result['boundary']['total_heat_after_j'])


def test_world_snapshot_and_active_field_restart_are_exact():
    first=make()
    first.advance(.1)
    checkpoint=first.to_dict()
    second=ActiveRegionFieldWorld.from_dict(checkpoint)
    assert first.to_dict()==second.to_dict()
    for _ in range(3):
        assert first.advance(.05)==second.advance(.05)
        assert first.to_dict()==second.to_dict()


def test_save_load_atomic_file_roundtrip(tmp_path):
    runtime=make()
    runtime.advance(.1)
    location=tmp_path/'region-world.json'
    assert runtime.save(location)==str(location)
    loaded=ActiveRegionFieldWorld.load(location)
    assert loaded.to_dict()==runtime.to_dict()
    assert not location.with_suffix('.json.tmp').exists()


def test_failed_water_or_heat_does_not_advance_world_clock():
    runtime=make()
    old=runtime.to_dict()
    with pytest.raises(ValueError,match='CFL'):
        runtime.advance(20.)
    assert runtime.to_dict()==old
    with pytest.raises(ValueError):
        runtime.advance(math.nan)
    assert runtime.to_dict()==old


def test_real_cpu_rigid_body_moves_on_same_authoritative_world_clock():
    runtime=make(add_body=True)
    before=float(runtime.world.mechanics.bodies['ball'].position[2])
    report=runtime.advance(.01,physics_step=.005)
    after=float(runtime.world.mechanics.bodies['ball'].position[2])
    assert after<before
    assert report['world_time_after_s']==pytest.approx(.01)
    assert runtime.world.time==pytest.approx(.01)
    assert runtime.surface_tiles[(0,0)].depth[0,0] <1.


def test_mechanics_preflight_failure_rolls_back_all_regions_and_time():
    runtime=make(add_body=True)
    prior=runtime.to_dict()
    with pytest.raises(ValueError,match='too many'):
        runtime.advance(1.,physics_step=1e-12)
    assert runtime.to_dict()==prior


def test_native_engine_is_not_silently_snapshotted_or_replaced():
    runtime=make()
    runtime.world._native_runtime=object()
    with pytest.raises(RuntimeError,match='native'):
        runtime.advance(.1)
    runtime.world._native_runtime=None
    assert runtime.world.time==0.


def test_bad_field_shape_rejects_without_partially_advancing_world():
    runtime=make()
    runtime.heat_tiles[(1,0)]=HeatField3D(
        np.ones((2,1,2)),np.ones((2,1,2)),np.ones((2,1,2)),
        np.ones((2,1,2)),1.)
    prior=runtime.to_dict()
    with pytest.raises(ValueError,match='mismatch'):
        runtime.advance(.1)
    assert runtime.to_dict()==prior


def test_runtime_refuses_world_with_unsnapshotable_external_ownership_guards():
    runtime=make()
    original=runtime.to_dict()
    runtime.world._topology_guards.append(lambda entity: None)
    with pytest.raises(RuntimeError,match='ownership guards'):
        runtime.advance(.1)
    assert runtime.to_dict()==original
    runtime.world._topology_guards.clear()
    runtime.world._geometry_edit_guards.append(lambda entity: None)
    with pytest.raises(RuntimeError,match='ownership guards'):
        runtime.advance(.1)
    assert runtime.to_dict()==original
    with pytest.raises(ValueError,match='ownership guards'):
        ActiveRegionFieldWorld(runtime.world,runtime.surface_tiles,
                               runtime.soil_tiles,runtime.heat_tiles)


def make_with_gas(seed=581):
    world=World(seed)
    surface={
        (0,0):SurfaceWater(np.ones((2,2)),np.zeros((2,2)),1.,.05),
        (1,0):SurfaceWater(np.zeros((2,2)),np.zeros((2,2)),1.,.05),
    }
    soil={
        (0,0):SoilWaterGrid(np.full((2,2),.8),np.ones((2,2)),
                            hydraulic_diffusivity_m2_s=.1),
        (1,0):SoilWaterGrid(np.full((2,2),.1),np.ones((2,2)),
                            hydraulic_diffusivity_m2_s=.1),
    }
    def field(temp):
        a=lambda x:np.full((2,2,2),x,dtype=float)
        return HeatField3D(a(temp),a(1.),a(1.),a(.1),1.)
    heat={(0,0):field(320.),(1,0):field(280.)}
    gas={
        (0,0):GasSpeciesField3D((2,2,2),1.,.1,
                                 {'O2':np.ones((2,2,2))}),
        (1,0):GasSpeciesField3D((2,2,2),1.,.1,
                                 {'O2':np.zeros((2,2,2))}),
    }
    return ActiveRegionFieldWorld(world,surface,soil,heat,gas)


def test_four_region_owner_world_clock_v2_snapshot_and_atomic_gas_diffusion():
    r=make_with_gas()
    report=r.advance(.1)
    assert r.world.time==pytest.approx(.1)
    assert r.to_dict()['version']==2
    assert report['boundary']['gas']['transported_moles']['O2']>0.
    assert report['boundary']['gas']['moles_after']==report['boundary']['gas']['moles_before']
    restored=ActiveRegionFieldWorld.from_dict(r.to_dict())
    assert restored.to_dict()==r.to_dict()
    assert restored.advance(.1)==r.advance(.1)
    assert restored.to_dict()==r.to_dict()


def test_four_owner_rejects_cfl_and_rolls_back_clock_and_all_fields():
    r=make_with_gas()
    for gas in r.gas_tiles.values():
        gas.diffusion_m2_s=10.
    original=r.to_dict()
    with pytest.raises(ValueError,match='CFL'):
        r.advance(.1)
    assert r.to_dict()==original


def test_four_owner_v1_snapshot_loads_without_gas():
    legacy=make()
    snapshot=legacy.to_dict()
    assert snapshot['version']==1
    restored=ActiveRegionFieldWorld.from_dict(snapshot)
    assert restored.gas_tiles is None
    assert restored.to_dict()==snapshot
