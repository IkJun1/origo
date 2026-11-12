"""F04 persisted closed 3D MAC flow drives real gas molecules through cells."""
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


def vortex(amplitude=.3):
    mac=IncompressibleMAC3D((2,2,2),dx=1.,density=1.2)
    psi=np.zeros((3,3))
    psi[1,1]=amplitude
    for k in range(2):
        for i in range(3):
            for j in range(2):
                mac.u[i,j,k]=psi[i,j+1]-psi[i,j]
        for i in range(2):
            for j in range(3):
                mac.v[i,j,k]=-(psi[i+1,j]-psi[i,j])
    assert np.max(np.abs(mac.divergence()))<1e-14
    return mac


def filled():
    oxygen=np.zeros((2,2,2))
    oxygen[0,0,0]=1.
    carbon=np.zeros((2,2,2))
    carbon[1,1,1]=2.
    return GasSpeciesField3D(
        (2,2,2),1.,0.,{'O2':oxygen,'CO2':carbon},flow=vortex())


def physical_world():
    surf={(0,0):SurfaceWater.flat(2,2,1.)}
    soil={(0,0):SoilWaterGrid.uniform((2,2),1.,
                                     infiltration_m_s=0.,
                                     hydraulic_diffusivity_m2_s=0.)}
    heat={(0,0):HeatField3D(
        np.full((2,2,2),300.),np.ones((2,2,2)),
        np.ones((2,2,2)),np.ones((2,2,2)),1.)}
    gas={(0,0):filled()}
    return ActiveRegionFieldWorld(World(493),surf,soil,heat,gas)


def test_closed_vortex_is_divergence_free_with_zero_normal_wall_flow():
    v=vortex()
    assert np.all(v.u[0]==0) and np.all(v.u[-1]==0)
    assert np.all(v.v[:,0]==0) and np.all(v.v[:,-1]==0)
    assert np.all(v.w==0)
    assert v.max_divergence<1e-12


def test_persisted_mac_velocity_is_owned_copy_not_external_mutable_alias():
    v=vortex()
    g=GasSpeciesField3D((2,2,2),1.,.1,{'O2':np.ones((2,2,2))},flow=v)
    before=g.to_dict()
    v.u[1,0,0]=123.
    assert g.to_dict()==before
    restored=GasSpeciesField3D.from_dict(before)
    assert restored.to_dict()==before
    restored.flow.u[1,0,0]=-999.
    assert g.to_dict()==before


def test_a_single_mac_face_transfers_exact_donor_cell_molar_stock():
    g=filled()
    m_before={n:g.total_moles(n) for n in ('O2','CO2')}
    n=g.step(g.flow,.1)
    assert n>0
    assert g.concentrations['O2'][1,0,0]==pytest.approx(.03)
    assert g.concentrations['O2'][0,0,0]==pytest.approx(.97)
    for name in ('O2','CO2'):
        assert g.total_moles(name)==pytest.approx(m_before[name],rel=2e-12)
        assert np.all(g.concentrations[name]>=0)


def test_mac_velocity_local_world_step_is_conservative_and_replayable():
    run=physical_world()
    original=run.to_dict()
    before={n:run.gas_tiles[(0,0)].total_moles(n) for n in ('O2','CO2')}
    answer=run.advance(.2,local_transport=True)
    assert run.world.time==pytest.approx(.2)
    assert answer['local_half_steps'][0]['gas_mac_flow_regions']==1
    assert answer['local_half_steps'][1]['gas_mac_advection_diffusion_steps']>0
    assert run.gas_tiles[(0,0)].concentrations['O2'][1,0,0]>0
    for name in before:
        assert run.gas_tiles[(0,0)].total_moles(name)==pytest.approx(before[name],rel=2e-12)
    assert run.gas_tiles[(0,0)].flow is not None
    reference=ActiveRegionFieldWorld.from_dict(original)
    assert reference.advance(.2,local_transport=True)==answer
    assert reference.to_dict()==run.to_dict()


def test_corrupt_non_solenoidal_or_wall_leaking_flow_rejected_at_owner_boundary():
    flow=vortex()
    c={'O2':np.ones((2,2,2))}
    flow.u[1,0,0]+=1.
    with pytest.raises(ValueError,match='divergence'):
        GasSpeciesField3D((2,2,2),1.,0.,c,flow=flow)
    flow=vortex()
    flow.u[0,0,0]=.01
    with pytest.raises(ValueError,match='closed-wall'):
        GasSpeciesField3D((2,2,2),1.,0.,c,flow=flow)
    flow=vortex()
    flow.u[1,0,0]=np.nan
    with pytest.raises(ValueError,match='finite'):
        GasSpeciesField3D((2,2,2),1.,0.,c,flow=flow)
    flow=vortex()
    with pytest.raises(ValueError,match='shape/pitch'):
        GasSpeciesField3D((3,2,2),1.,0.,
                           {'O2':np.ones((3,2,2))},flow=flow)


def test_paged_and_disk_vortex_move_gas_without_losing_velocity(tmp_path):
    full=physical_world()
    # Include a second zero-flow region, so the first region can be cold-paged.
    another=GasSpeciesField3D((2,2,2),1.,0.,{'O2':np.zeros((2,2,2)),
                                            'CO2':np.zeros((2,2,2))})
    extra=physical_world()
    for key in ('surface_tiles','soil_tiles','heat_tiles','gas_tiles'):
        owner=getattr(extra,key)
        owner[(1,0)]=(another if key=='gas_tiles' else
                       getattr(physical_world(),key)[(0,0)])
    full=ActiveRegionFieldWorld.from_dict(extra.to_dict())
    pager=PagedRegionFieldWorld(extra)
    pager.transition((0,0),'UNLOADED')
    disk=DiskBackedRegionWorld.create(tmp_path/'gas-vortex',pager)
    output=disk.advance(.12,local_transport=True)
    full.advance(.12,local_transport=True)
    assert output['local_half_steps'][0]['gas_mac_flow_regions']==1
    assert disk.materialized_snapshot()==full.to_dict()
    loaded=DiskBackedRegionWorld.load(disk.root)
    assert loaded.materialized_snapshot()==full.to_dict()
    assert loaded.read_region((0,0))['fields']['gas']['flow'] is not None



def test_direct_gas_step_rolls_back_all_species_when_second_fails(monkeypatch):
    gas=filled()
    original=gas.to_dict()
    velocity=gas.flow
    method=velocity.advect_density
    calls=[0]
    def fail_second(arr,seconds,**kwargs):
        calls[0]+=1
        if calls[0]==2:
            raise RuntimeError('injected second gas transport failure')
        return method(arr,seconds,**kwargs)
    monkeypatch.setattr(velocity,'advect_density',fail_second)
    with pytest.raises(RuntimeError,match='second gas transport'):
        gas.step(velocity,.05)
    assert gas.to_dict()==original


def test_direct_gas_step_rejects_boolean_or_invalid_time_without_any_change():
    gas=filled()
    before=gas.to_dict()
    for dt in (True,False,0.,-1.,math.inf,math.nan):
        with pytest.raises(ValueError,match='time'):
            gas.step(gas.flow,dt)
        assert gas.to_dict()==before
