import numpy as np
import pytest
from systema.t_thermal.heat_field import HeatField3D
from systema.e_electromagnetism.electrostatic_field import ElectrostaticField3D
from systema.f_fluids.mac_fluid import IncompressibleMAC3D
from systema.connections.coupling import CoupledSimulator
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body


def heat(nx=4):
    return HeatField3D(np.full((nx,nx,nx),300.),np.full((nx,nx,nx),1000.),
                       np.full((nx,nx,nx),1000.),np.full((nx,nx,nx),2.),.1)

def test_heat_3d_closed_energy_and_positive():
    f=heat();f.temperature[0,:,:]=600.
    initial=f.energy_j
    n=f.step(1000)
    assert n>1
    assert np.isclose(f.energy_j,initial,rtol=1e-12)
    assert 300<=f.temperature.min()<f.temperature.max()<600
    assert f.temperature[1,0,0]>300

def test_heat_grid_snapshot():
    f=heat(3);f.temperature[1,1,1]=380
    f2=HeatField3D.from_dict(f.to_dict())
    assert f2.energy_j==f.energy_j

def test_heat_sources_match_joules():
    f=heat();q=np.zeros((4,4,4));q[0,0,0]=12345
    previous=f.energy_j;f.add_heat_j(q)
    assert np.isclose(f.energy_j-previous,12345)

def test_electrostatic_parallel_plates_linear():
    eps=np.full((5,3,3),8.8541878128e-12)
    electrodes=np.zeros_like(eps,dtype=bool);electrodes[0]=True;electrodes[-1]=True
    volt=np.zeros_like(eps);volt[-1]=12
    solver=ElectrostaticField3D(eps,np.zeros_like(eps),electrodes,volt,1.)
    phi=solver.solve()
    assert np.allclose(phi[:,1,1],[0,3,6,9,12],atol=1e-8)
    assert np.allclose(solver.electric_field(phi)[:,:,:,0],-3.,atol=1e-8)

def test_electrostatics_persistence_and_input_validation():
    eps=np.ones((3,3,3));mask=np.zeros_like(eps,dtype=bool);mask[0]=True
    e=ElectrostaticField3D(eps,np.zeros_like(eps),mask,np.zeros_like(eps),1.)
    assert np.array_equal(e.solve(),ElectrostaticField3D.from_dict(e.to_dict()).solve())
    with pytest.raises(ValueError):ElectrostaticField3D(eps,np.zeros_like(eps),np.zeros_like(mask),np.zeros_like(eps),1.)

def test_3d_mac_pressure_projection_and_reload():
    f=IncompressibleMAC3D((5,4,3),.2)
    g=np.random.default_rng(123)
    f.u[1:-1]=g.normal(size=f.u[1:-1].shape)
    f.v[:,1:-1]=g.normal(size=f.v[:,1:-1].shape)
    f.w[:,:,1:-1]=g.normal(size=f.w[:,:,1:-1].shape)
    assert f.max_divergence>1
    p=f.project(.01)
    assert np.isfinite(p).all()
    assert f.max_divergence<1e-10
    assert IncompressibleMAC3D.from_dict(f.to_dict()).max_divergence<1e-10

def test_3d_mac_zero_field_invariant():
    f=IncompressibleMAC3D((3,3,3))
    assert f.max_divergence==0
    assert np.allclose(f.project(.01),0)

def test_coupled_heat_field_exchange_closed_pair():
    w=World(5)
    b=Body('thermal',position=[1,1,2],mass=1.,temperature=500.)
    w.add_body(b)
    sim=CoupledSimulator(w)
    sim.register_thermal('thermal')
    grid=heat(2)
    sim.heat_fields['local']=grid
    sim.link_heat_field('thermal','local',(0,0,0),5.)
    before=sim.thermal['thermal'].energy_j+grid.energy_j
    sim._field_step(2)
    after=sim.thermal['thermal'].energy_j+grid.energy_j
    assert abs(after-before)<1e-7
    assert sim.thermal['thermal'].temp_k<500
    assert grid.temperature[0,0,0]>300

def test_coupled_field_save_reload(tmp_path):
    w=World(10);w.add_body(Body('a',position=[1,1,1],mass=1.))
    s=CoupledSimulator(w);s.register_thermal('a');s.heat_fields['h']=heat(2)
    s.link_heat_field('a','h',(0,0,0),2.)
    s.fluid_fields['flow']=IncompressibleMAC3D((2,2,2))
    ep=np.ones((2,2,2));mask=np.zeros_like(ep,dtype=bool);mask[0]=True
    s.electro_fields['em']=ElectrostaticField3D(ep,np.zeros_like(ep),mask,np.zeros_like(ep),1.)
    s.step(.001)
    p=tmp_path/'sim.json';s.save(p)
    loaded=CoupledSimulator.load(p)
    assert loaded.heat_fields.keys()==s.heat_fields.keys()
    assert loaded.electro_fields.keys()==s.electro_fields.keys()
    assert loaded.fluid_fields.keys()==s.fluid_fields.keys()
    assert loaded.heat_field_links==s.heat_field_links

def test_incompressible_local_fluid_full_step():
    f=IncompressibleMAC3D((4,4,4),.2,density=1000.)
    rng=np.random.default_rng(17)
    f.u[1:-1]=rng.normal(scale=.2,size=f.u[1:-1].shape)
    f.v[:,1:-1]=rng.normal(scale=.2,size=f.v[:,1:-1].shape)
    f.w[:,:,1:-1]=rng.normal(scale=.2,size=f.w[:,:,1:-1].shape)
    n=f.step(.01,viscosity_m2_s=.002,acceleration=(0.1,0,0))
    assert n>=1
    assert f.max_divergence<1e-10
    assert all(np.isfinite(arr).all() for arr in (f.u,f.v,f.w))

def test_incompressible_local_fluid_rest_state():
    f=IncompressibleMAC3D((3,3,3))
    f.step(2.)
    assert np.array_equal(f.u,np.zeros_like(f.u))
    assert np.array_equal(f.v,np.zeros_like(f.v))
    assert np.array_equal(f.w,np.zeros_like(f.w))


def test_mac_pressure_operator_cached_and_conservative():
    f=IncompressibleMAC3D((8,7,6),.2)
    rng=np.random.default_rng(17)
    f.u[1:-1]=rng.normal(size=f.u[1:-1].shape)
    f.v[:,1:-1]=rng.normal(size=f.v[:,1:-1].shape)
    f.w[:,:,1:-1]=rng.normal(size=f.w[:,:,1:-1].shape)
    f.project(.01)
    operator=f._pressure_operator
    assert operator is not None
    assert f.max_divergence<1e-10
    f.project(.01)
    assert f._pressure_operator is operator
    assert f.max_divergence<1e-10
