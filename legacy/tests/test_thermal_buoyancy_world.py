"""T01/F04: physical temperature buoyancy changes persisted MAC gas velocity.

The Boussinesq term operates only in its small-relative-temperature range
and is a one-way approximation with unresolved gravitational/kinetic work.
All gas, heat, and World changes are staged in a single candidate transaction.
"""
import math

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


def world(two=True,excess_k=15.):
    surface,soil,heat,gas={},{},{},{}
    for x in range(2 if two else 1):
        key=(x,0)
        t=np.full((2,2,2),300.)
        if x==0:
            t[0,0,0]+=excess_k
        oxygen=np.full((2,2,2),.15)
        oxygen[0,0,0]=1.
        surface[key]=SurfaceWater.flat(2,2,dx=1.)
        soil[key]=SoilWaterGrid.uniform(
            (2,2),1.,infiltration_m_s=0.,hydraulic_diffusivity_m2_s=0.)
        heat[key]=HeatField3D(
            t,np.full((2,2,2),1.2),
            np.full((2,2,2),1000.),
            np.full((2,2,2),1e-9),1.)
        gas[key]=GasSpeciesField3D(
            (2,2,2),1.,0.,
            {'O2':oxygen,'CO2':np.full((2,2,2),.35)},
            flow=IncompressibleMAC3D((2,2,2),dx=1.,density=1.2)
                 if x==0 else None)
    return ActiveRegionFieldWorld(World(4911),surface,soil,heat,gas)


def budgets(sim):
    return dict(
        water=sum(s.volume_m3+sim.soil_tiles[k].stored_water_m3+
                  sim.soil_tiles[k].atmospheric_water_m3
                  for k,s in sim.surface_tiles.items()),
        heat=sum(t.energy_j for t in sim.heat_tiles.values()),
        O2=sum(g.total_moles('O2') for g in sim.gas_tiles.values()),
        CO2=sum(g.total_moles('CO2') for g in sim.gas_tiles.values()))


def test_thermal_hotspot_creates_real_vertical_mac_flow_and_advects_gas_heat():
    sim=world()
    passive=ActiveRegionFieldWorld.from_dict(sim.to_dict())
    initial=budgets(sim)
    report=sim.advance(.12,local_transport=True,
                       gas_heat_advection=True,thermal_buoyancy=True)
    passive.advance(.12,local_transport=True,gas_heat_advection=True)
    a=sim.gas_tiles[(0,0)].flow
    assert np.max(np.abs(a.w))>1e-7
    assert a.max_divergence<1e-9
    assert np.all(a.w[:,:,0]==0) and np.all(a.w[:,:,-1]==0)
    assert report['local_half_steps'][0]['buoyancy_mac_regions']==1
    assert report['local_half_steps'][1]['buoyancy_peak_vertical_m_s']>0.
    assert report['local_half_steps'][0]['unresolved_buoyancy_kinetic_delta_j']>0.
    assert sim.gas_tiles[(0,0)].to_dict()!=passive.gas_tiles[(0,0)].to_dict()
    assert sim.heat_tiles[(0,0)].to_dict()!=passive.heat_tiles[(0,0)].to_dict()
    for name,value in initial.items():
        assert budgets(sim)[name]==pytest.approx(value,rel=2e-12,abs=1e-8)
    assert sim.world.time==pytest.approx(.12)
    saved=sim.to_dict()
    assert ActiveRegionFieldWorld.from_dict(saved).to_dict()==saved


def test_uniform_reference_kelvin_does_not_invent_vertical_flow():
    sim=world(two=False,excess_k=0.)
    report=sim.advance(.08,local_transport=True,
                       gas_heat_advection=True,thermal_buoyancy=True)
    assert np.count_nonzero(sim.gas_tiles[(0,0)].flow.w)==0
    assert report['local_half_steps'][0]['buoyancy_mac_regions']==0
    assert report['local_half_steps'][0]['unresolved_buoyancy_kinetic_delta_j']==0.


def test_small_perturbation_restriction_preserves_original_on_failure():
    sim=world(two=False,excess_k=50.)
    original=sim.to_dict()
    with pytest.raises(ValueError,match='Boussinesq validity'):
        sim.advance(.1,local_transport=True,
                    gas_heat_advection=True,thermal_buoyancy=True)
    assert sim.to_dict()==original


@pytest.mark.parametrize('reference',[0.,math.inf,math.nan,-300.,True,'invalid'])
def test_invalid_reference_temperature_fails_closed(reference):
    sim=world(two=False)
    old=sim.to_dict()
    with pytest.raises(ValueError,match='reference Kelvin'):
        sim.advance(.05,local_transport=True,gas_heat_advection=True,
                    thermal_buoyancy=True,buoyancy_reference_k=reference)
    assert sim.to_dict()==old


def test_buoyancy_requires_explicit_heat_transport_and_rejects_non_bool():
    sim=world(two=False)
    before=sim.to_dict()
    with pytest.raises(ValueError,match='gas_heat_advection=True'):
        sim.advance(.05,local_transport=True,thermal_buoyancy=True)
    with pytest.raises(ValueError,match='switches'):
        sim.advance(.05,local_transport=True,gas_heat_advection=True,
                    thermal_buoyancy=1)
    assert sim.to_dict()==before


def test_failed_pressure_projection_does_not_mutate_authoritative_field(monkeypatch):
    sim=world(two=False)
    original=sim.to_dict()
    def rejected(*args,**kwargs):
        raise RuntimeError('injected failure in 3D pressure projection')
    monkeypatch.setattr(IncompressibleMAC3D,'project',rejected)
    with pytest.raises(RuntimeError,match='pressure projection'):
        sim.advance(.1,local_transport=True,gas_heat_advection=True,
                    thermal_buoyancy=True)
    assert sim.to_dict()==original


def test_cold_disk_world_keeps_projected_flow_and_matches_all_resident(tmp_path):
    full=world()
    pager=PagedRegionFieldWorld(ActiveRegionFieldWorld.from_dict(full.to_dict()))
    pager.transition((0,0),'UNLOADED')
    disk=DiskBackedRegionWorld.create(tmp_path/'buoyant-world',pager)
    initial=budgets(full)
    for seconds in (.05,.08,.07):
        actual=disk.advance(seconds,local_transport=True,
                            gas_heat_advection=True,thermal_buoyancy=True,
                            adaptive_boundary=True,trace_face_ledger=True)
        expected=full.advance(seconds,local_transport=True,
                             gas_heat_advection=True,thermal_buoyancy=True,
                             adaptive_boundary=True,trace_face_ledger=True)
        assert actual['adaptive_boundary']==expected['adaptive_boundary']
        assert disk.materialized_snapshot()==full.to_dict()
        disk=DiskBackedRegionWorld.load(disk.root)
        assert disk.materialized_snapshot()==full.to_dict()
    assert np.max(np.abs(full.gas_tiles[(0,0)].flow.w))>0.
    assert disk.read_region((0,0))['fields']['gas']['flow'] is not None
    assert disk.world_time_s==pytest.approx(.2)
    for name,value in initial.items():
        assert budgets(full)[name]==pytest.approx(value,rel=2e-12,abs=1e-8)


def test_world_buoyant_flow_is_registration_order_deterministic():
    first=world()
    second=ActiveRegionFieldWorld.from_dict(first.to_dict())
    for name in ('surface_tiles','soil_tiles','heat_tiles','gas_tiles'):
        values=getattr(second,name)
        setattr(second,name,dict(reversed(list(values.items()))))
    a=first.advance(.1,local_transport=True,gas_heat_advection=True,
                    thermal_buoyancy=True)
    b=second.advance(.1,local_transport=True,gas_heat_advection=True,
                     thermal_buoyancy=True)
    assert a==b
    assert first.to_dict()==second.to_dict()
