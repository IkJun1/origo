"""v0.10: conserved per-species sensible enthalpy in a closed gas grid."""
import copy
import numpy as np
import pytest
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.f_fluids.mac_fluid import IncompressibleMAC3D
from systema.t_thermal.heat_field import HeatField3D
from systema.t_thermal.mixture_thermal import MOLAR_CV_J_MOL_K, MixtureThermalLink, mixture_capacity_density, transport_mixture_heat


def make_sim(diffusion=2e-3):
    sim=CoupledSimulator(World(319))
    shape=(5,5,4);dx=.1
    flow=IncompressibleMAC3D(shape,dx,density=1.2)
    stream=np.zeros((shape[0]+1,shape[1]+1,shape[2]))
    stream[2,2,2]=.02
    flow.u[1:-1]=(stream[1:-1,1:]-stream[1:-1,:-1])/dx
    flow.v[:,1:-1]=-(stream[1:,1:-1]-stream[:-1,1:-1])/dx
    assert flow.max_divergence < 1e-14
    sim.fluid_fields['wind']=flow
    gas=sim.register_gas_field('wind',diffusion_m2_s=diffusion)
    gas.deposit('O2',(1,1,2),.1)
    gas.deposit('CO2',(2,2,2),.09)
    gas.deposit('N2',(3,1,2),.2)
    t=np.full(shape,300.);t[1,1,2]=540.;t[2,2,2]=380.
    heat=HeatField3D(t,np.ones(shape),np.full(shape,80.),np.full(shape,1e-7),dx)
    sim.heat_fields['air_heat']=heat
    link=sim.link_mixture_thermal_transport('wind','air_heat',80.)
    return sim,gas,heat,link


def test_species_dependent_capacity_and_saved_energy():
    sim,gas,heat,link=make_sim()
    assert heat.cp[1,1,2]==pytest.approx(80+21.1*.1/.001)
    assert heat.cp[2,2,2]==pytest.approx(80+28.5*.09/.001)
    energy=np.sum(mixture_capacity_density(gas,link)*heat.temperature)*gas.cell_volume_m3
    assert heat.energy_j==pytest.approx(energy)


def test_closed_species_and_energy_conserve_with_advection_and_diffusion():
    sim,gas,heat,link=make_sim()
    mols={s:gas.total_moles(s) for s in gas.concentrations}
    e0=heat.energy_j;t0=heat.temperature.copy()
    sim.step(.08)
    assert sim.diagnostics.mixture_thermal_substeps>0
    assert sim.diagnostics.gas_transport_substeps==0  # not transported twice
    assert sim.diagnostics.gas_heat_advection_substeps==0
    for s,n in mols.items():assert gas.total_moles(s)==pytest.approx(n,rel=1e-13)
    assert heat.energy_j==pytest.approx(e0,rel=1e-12)
    assert not np.allclose(heat.temperature,t0)
    assert np.all(heat.temperature>0)
    assert sim.diagnostics.species_exchange_sensible_enthalpy_j==pytest.approx(0.,abs=1e-10)


def test_equilibrium_temperature_unchanged_when_species_diffuse():
    sim,gas,heat,link=make_sim(diffusion=.01)
    heat.temperature[:]=333.
    sim.step(.1)
    assert np.max(abs(heat.temperature-333.))<1e-9


def test_species_source_enthalpy_explicitly_bookkept():
    sim,gas,heat,link=make_sim(diffusion=0.)
    heat.conductivity[:]=1e-15
    before=heat.energy_j
    cell=(1,1,2); temp=heat.temperature[cell]
    gas.deposit('CO2',cell,.05)
    sim.step(.001)
    transferred=.05 * MOLAR_CV_J_MOL_K['CO2'] * temp
    assert sim.diagnostics.species_exchange_sensible_enthalpy_j==pytest.approx(transferred,rel=1e-10)
    assert heat.energy_j==pytest.approx(before+transferred,rel=1e-12)


def test_snapshot_restart_and_legacy_compatibility():
    sim,_,_,_=make_sim()
    sim.step(.01)
    stored=copy.deepcopy(sim.to_dict())
    assert stored['version']==11
    assert len(stored['mixture_thermal_links'])==1
    restarted=CoupledSimulator.from_dict(stored)
    assert restarted.mixture_thermal_links==sim.mixture_thermal_links
    for _ in range(2):
        sim.step(.02); restarted.step(.02)
    assert restarted.heat_fields['air_heat'].energy_j==pytest.approx(sim.heat_fields['air_heat'].energy_j)
    assert np.allclose(restarted.heat_fields['air_heat'].temperature,sim.heat_fields['air_heat'].temperature)
    assert restarted.tracked_reactive_elements()==pytest.approx(sim.tracked_reactive_elements())
    legacy=copy.deepcopy(stored);legacy['version']=5;legacy.pop('mixture_thermal_links')
    read_old=CoupledSimulator.from_dict(legacy)
    assert read_old.mixture_thermal_links==[]
    assert read_old.to_dict()['version']==11


def test_mixture_link_incompatible_with_fixed_capacity_mode_and_bad_grid():
    sim,gas,heat,_=make_sim()
    with pytest.raises(ValueError,match='duplicate'):
        sim.link_mixture_thermal_transport('wind','air_heat',80.)
    with pytest.raises(ValueError,match='mutually exclusive'):
        sim.link_gas_heat_advection('wind','air_heat')
    with pytest.raises(ValueError,match='positive'):
        MixtureThermalLink('wind','air_heat',float('nan'),MOLAR_CV_J_MOL_K)
    with pytest.raises(ValueError,match='every'):
        MixtureThermalLink('wind','air_heat',80.,{'O2':21.})
    sim2,_,_,_=make_sim()
    sim2.mixture_thermal_links=[]
    sim2.gas_heat_links.append(('wind','air_heat'))
    with pytest.raises(ValueError,match='mutually exclusive'):
        sim2.link_mixture_thermal_transport('wind','air_heat',80.)


def test_invalid_flow_is_transactional():
    sim,gas,heat,link=make_sim()
    gas_before=gas.to_dict();temp=heat.temperature.copy();cp=heat.cp.copy()
    sim.fluid_fields['wind'].u[1,1,1]=20.
    with pytest.raises(ValueError,match='divergence-free'):
        transport_mixture_heat(gas,heat,sim.fluid_fields['wind'],link,.1)
    assert gas.to_dict()==gas_before
    assert np.array_equal(heat.temperature,temp)
    assert np.array_equal(heat.cp,cp)


def test_diffusion_zero_flow_still_conserves_molar_heat():
    sim,gas,heat,link=make_sim(diffusion=.008)
    flow=sim.fluid_fields['wind'];flow.u[:]=0;flow.v[:]=0;flow.w[:]=0
    before=heat.energy_j
    sim.step(.06)
    assert heat.energy_j==pytest.approx(before,rel=1e-12)
    assert np.any(gas.concentrations['CO2']!=0)


def test_mixture_thermal_with_live_surface_chemistry_preserves_elements():
    from systema.k_mechanics.mechanics import Body
    from systema.m_matter.geometry import VoxelSolid
    from systema.c_chemistry.chemistry import Mixture
    from systema.c_chemistry.reactive_objects import ReactiveObject
    world=World(415)
    world.mechanics.gravity[:]=0.
    world.mechanics.ground_z=-100.
    world.add_body(Body('fuel',[2.,2.,2.],material='wood'),VoxelSolid.block((.2,.2,.2),.05,'wood'))
    sim=CoupledSimulator(world)
    node=sim.register_thermal('fuel');node.temp_k=850.;node.area=0.;node.emissivity=0.
    sim.ambient_k=850.
    sim.attach_reactive_object('fuel',ReactiveObject(Mixture({'WOOD':10.})))
    flow=IncompressibleMAC3D((6,6,6),.1,density=1.2)
    sim.fluid_fields['air']=flow
    gas=sim.register_gas_field('air',diffusion_m2_s=0.)
    for cell in np.ndindex(flow.shape):gas.deposit('O2',cell,.01)
    heat=HeatField3D(np.full(flow.shape,350.),np.ones(flow.shape),np.full(flow.shape,80.),np.full(flow.shape,1e-8),flow.dx)
    sim.heat_fields['heat']=heat
    sim.link_surface_exchange('fuel','air',(1.7,1.7,1.7),.1,release_rate_per_s=10.,heat_field_id='heat',heat_fraction=.6)
    sim.link_mixture_thermal_transport('air','heat',80.)
    before=sim.tracked_reactive_elements()
    sim.step(.05)
    assert sim.diagnostics.chemical_events>0
    assert sim.diagnostics.mixture_thermal_substeps>0
    assert gas.total_moles('CO2')>0
    assert sim.tracked_reactive_elements()==pytest.approx(before,abs=1e-10)
    assert np.all(heat.cp>0)
    assert np.isfinite(sim.diagnostics.species_exchange_sensible_enthalpy_j)


def test_nonuniform_effective_capacity_in_heat_conduction_energy_conservation():
    sim,gas,heat,_=make_sim()
    initial=heat.energy_j
    heat.conductivity[:]=2.0
    heat.step(.02)
    assert heat.energy_j==pytest.approx(initial,rel=1e-12)


def test_nonfinite_species_capacity_rejected_without_partial_registration():
    sim,gas,heat,link=make_sim()
    sim.mixture_thermal_links=[]
    original=heat.cp.copy()
    wrong=dict(MOLAR_CV_J_MOL_K);wrong['CO2']=float('inf')
    with pytest.raises(ValueError,match='finite'):
        sim.link_mixture_thermal_transport('wind','air_heat',80.,wrong)
    assert sim.mixture_thermal_links==[]
    assert np.array_equal(heat.cp,original)
