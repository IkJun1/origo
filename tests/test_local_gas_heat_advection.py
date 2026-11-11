"""T01/F04: real 3D MAC gas carrier advects sensible heat without double-counting.

This opt-in one-way coupling uses existing authoritative HeatField3D energy
and GasSpeciesField3D velocity, not a shadow thermal inventory.
"""
import numpy as np
import pytest

from systema.w_world.active_region_runtime import ActiveRegionFieldWorld
from systema.w_world.disk_region_store import DiskBackedRegionWorld
from systema.g_ecology.ecohydrology import SoilWaterGrid
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.mac_fluid import IncompressibleMAC3D
from systema.f_fluids.fluids import SurfaceWater
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.w_world.region_residency import PagedRegionFieldWorld
from systema.w_world.world import World


def vortex(speed=.3):
    mac=IncompressibleMAC3D((2,2,2),dx=1.,density=1.2)
    stream=np.zeros((3,3))
    stream[1,1]=speed
    for z in (0,1):
        for x in range(3):
            for y in range(2):
                mac.u[x,y,z]=stream[x,y+1]-stream[x,y]
        for x in range(2):
            for y in range(3):
                mac.v[x,y,z]=-(stream[x+1,y]-stream[x,y])
    assert mac.max_divergence<1e-12
    return mac


def owned_world(two=True):
    water,soil,heat,gas={},{},{},{}
    for x in range(2 if two else 1):
        key=(x,0)
        temperature=np.full((2,2,2),300.+8*x)
        temperature[0,0,0]+=40.
        oxygen=np.full((2,2,2),.3)
        oxygen[0,0,0]+=.7
        water[key]=SurfaceWater.flat(2,2,dx=1.)
        soil[key]=SoilWaterGrid.uniform(
            (2,2),1.,infiltration_m_s=0.,hydraulic_diffusivity_m2_s=0.)
        heat[key]=HeatField3D(
            temperature,np.full((2,2,2),1.2),
            np.full((2,2,2),1000.),np.full((2,2,2),1e-9),1.)
        gas[key]=GasSpeciesField3D(
            (2,2,2),1.,0.,
            {'O2':oxygen,'CO2':np.full((2,2,2),.2)},
            flow=vortex() if x==0 else None)
    return ActiveRegionFieldWorld(World(491),water,soil,heat,gas)


def budget(sim):
    return dict(
        water=sum(v.volume_m3+sim.soil_tiles[k].stored_water_m3+
                  sim.soil_tiles[k].atmospheric_water_m3
                  for k,v in sim.surface_tiles.items()),
        heat=sum(h.energy_j for h in sim.heat_tiles.values()),
        O2=sum(g.total_moles('O2') for g in sim.gas_tiles.values()),
        CO2=sum(g.total_moles('CO2') for g in sim.gas_tiles.values()))


def assert_budget(actual,initial):
    for key in initial:
        assert actual[key]==pytest.approx(initial[key],rel=2e-12,abs=1e-8)


def test_opt_in_gas_sensible_heat_transport_changes_real_3d_field():
    coupled=owned_world()
    uncoupled=ActiveRegionFieldWorld.from_dict(coupled.to_dict())
    initial=budget(coupled)
    old=float(coupled.heat_tiles[(0,0)].temperature[1,0,0])
    report=coupled.advance(.2,local_transport=True,gas_heat_advection=True)
    uncoupled.advance(.2,local_transport=True)
    assert report['local_half_steps'][0]['heat_mac_flow_regions']==1
    assert report['local_half_steps'][1]['heat_mac_advection_substeps']>=2
    assert report['local_half_steps'][1]['gas_mac_flow_regions']==1
    assert coupled.heat_tiles[(0,0)].temperature[1,0,0]>old
    assert coupled.heat_tiles[(0,0)].temperature.tolist()!=uncoupled.heat_tiles[(0,0)].temperature.tolist()
    assert_budget(budget(coupled),initial)
    assert coupled.gas_tiles[(0,0)].to_dict()==uncoupled.gas_tiles[(0,0)].to_dict()
    replay=ActiveRegionFieldWorld.from_dict(coupled.to_dict())
    assert coupled.advance(.15,local_transport=True,gas_heat_advection=True)==replay.advance(
        .15,local_transport=True,gas_heat_advection=True)
    assert coupled.to_dict()==replay.to_dict()


def test_nonuniform_heat_capacity_refused_with_full_rollback():
    sim=owned_world()
    sim.heat_tiles[(0,0)].cp[0,0,0]=900.
    old=sim.to_dict()
    with pytest.raises(ValueError,match='uniform volumetric heat capacity'):
        sim.advance(.2,local_transport=True,gas_heat_advection=True)
    assert sim.to_dict()==old


def test_heat_density_must_equal_gas_mac_density():
    sim=owned_world()
    sim.heat_tiles[(0,0)].density[:]=1.
    old=sim.to_dict()
    with pytest.raises(ValueError,match='density to match'):
        sim.advance(.2,local_transport=True,gas_heat_advection=True)
    assert sim.to_dict()==old


def test_invalid_switch_and_missing_gas_owner_do_not_change_world():
    sim=owned_world()
    old=sim.to_dict()
    with pytest.raises(ValueError,match='local_transport=True'):
        sim.advance(.1,gas_heat_advection=True)
    with pytest.raises(ValueError,match='switches'):
        sim.advance(.1,local_transport=True,gas_heat_advection=1)
    assert sim.to_dict()==old
    no_gas=ActiveRegionFieldWorld(
        sim.world,sim.surface_tiles,sim.soil_tiles,sim.heat_tiles)
    with pytest.raises(ValueError,match='registered gas'):
        no_gas.advance(.1,local_transport=True,gas_heat_advection=True)
    assert sim.to_dict()==old


def test_paged_and_disk_restart_with_adaptive_boundary_and_event_journal(tmp_path):
    full=owned_world()
    before=budget(full)
    pager=PagedRegionFieldWorld(
        ActiveRegionFieldWorld.from_dict(full.to_dict()))
    pager.transition((0,0),'UNLOADED')
    disk=DiskBackedRegionWorld.create(tmp_path/'coupled',pager)
    for duration in (.12,.17,.11):
        report=disk.advance(duration,local_transport=True,
            gas_heat_advection=True,adaptive_boundary=True,trace_face_ledger=True)
        expected=full.advance(duration,local_transport=True,
            gas_heat_advection=True,adaptive_boundary=True,trace_face_ledger=True)
        assert report['adaptive_boundary']==expected['adaptive_boundary']
        assert disk.materialized_snapshot()==full.to_dict()
        disk=DiskBackedRegionWorld.load(disk.root)
        assert disk.materialized_snapshot()==full.to_dict()
    assert disk.read_region((0,0))['fields']['gas']['flow'] is not None
    assert_budget(budget(full),before)
    assert disk.world_time_s==pytest.approx(.4)


def test_pager_rejects_unproven_zero_flux_culling_with_heat_advection():
    pager=PagedRegionFieldWorld(owned_world())
    pager.transition((0,0),'DORMANT')
    old=pager.to_dict()
    with pytest.raises(ValueError,match='incompatible'):
        pager.advance(.1,cull_zero_flux=True,local_transport=True,
                      gas_heat_advection=True)
    assert pager.to_dict()==old


def test_heat_convection_independent_of_region_registration_order():
    a=owned_world()
    b=ActiveRegionFieldWorld.from_dict(a.to_dict())
    for attr in ('surface_tiles','soil_tiles','heat_tiles','gas_tiles'):
        tiles=getattr(b,attr)
        setattr(b,attr,dict(reversed(list(tiles.items()))))
    ra=a.advance(.25,local_transport=True,gas_heat_advection=True)
    rb=b.advance(.25,local_transport=True,gas_heat_advection=True)
    assert ra==rb
    assert a.to_dict()==b.to_dict()
