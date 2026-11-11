import numpy as np
import pytest
from systema.m_matter.geometry import VoxelSolid
from systema.c_chemistry.reactive_objects import ReactiveObject
from systema.c_chemistry.chemistry import Mixture
from systema.w_world.world import World,DAY
from systema.w_world.disturbances import Disturbance,radial_events
from systema.k_mechanics.mechanics import Body
from systema.connections.coupling import CoupledSimulator


def test_reactive_object_mass_elements_and_geometry():
    m=ReactiveObject(Mixture({'WOOD':10}),Mixture({'O2':60}))
    old=m.total_mass();elements=m.total_elements()
    solid=VoxelSolid.block([.2,.2,.2],.02,'wood')
    old_solid=m.condensed.mass_kg
    events=m.step(800,20)
    m.adapt_solid_geometry(solid,old_solid)
    assert len(events)==1
    assert np.isclose(old,m.total_mass())
    assert all(np.isclose(elements[x],v) for x,v in m.total_elements().items())
    assert np.isclose(solid.mass,m.condensed.mass_kg)
    assert solid.occupied<1000
    assert ReactiveObject.from_dict(m.to_dict()).total_mass()==pytest.approx(m.total_mass())

def test_effective_voxel_mass_and_fracture_conservation():
    solid=VoxelSolid.block([.2,.2,.2],.02,'flint')
    solid.effective_mass_kg=2.5
    mass,com,inertia=solid.mass_properties()
    assert mass==pytest.approx(2.5)
    parts=solid.slice_plane([0,0,0],[1,0,0],1e12)
    assert len(parts)==2
    assert sum(x.mass for x in parts)==pytest.approx(mass)
    assert sum(x.mass_properties()[0] for x in parts)==pytest.approx(mass)

def test_reactive_world_coupled_and_saved(tmp_path):
    w=World(22);s=VoxelSolid.block([.2,.2,.2],.02,'wood')
    w.add_body(Body('log',position=[2.,2.,2.],material='wood'),solid=s)
    sim=CoupledSimulator(w);sim.register_thermal('log')
    chem=ReactiveObject(Mixture({'WOOD':10}),Mixture({'O2':60}))
    sim.attach_reactive_object('log',chem)
    sim.thermal['log'].temp_k=800
    oldmass=chem.total_mass()
    sim.step(.25)
    assert w.mechanics.bodies['log'].mass==pytest.approx(chem.condensed.mass_kg)
    assert w.geometry['log'].mass==pytest.approx(chem.condensed.mass_kg)
    assert chem.total_mass()==pytest.approx(oldmass)
    save=tmp_path/'sim.json';sim.save(save)
    restored=CoupledSimulator.load(save)
    assert restored.reactive_objects['log'].total_mass()==pytest.approx(oldmass)
    assert restored.world.geometry['log'].mass==pytest.approx(w.geometry['log'].mass)

def test_disturbance_order_independence_after_long_idle():
    p=Disturbance(3,3,1,'fire',128.,290.,.5,500.)
    assert len(radial_events(p))>1
    a=World(123);b=World(123)
    a.schedule_disturbance(p);b.schedule_disturbance(p)
    a.advance_calendar(365);b.advance_calendar(365)
    coords=[(3,3),(4,3),(3,4),(2,2),(1,1)]
    left={k:a.get_region(*k).to_dict() for k in coords}
    right={k:b.get_region(*k).to_dict() for k in reversed(coords)}
    assert left==right
    assert left[(3,3)]['fire_damage']>left[(1,1)]['fire_damage']
    saved=a.to_dict()
    a2=World.from_dict(saved)
    assert a2.get_region(4,3).to_dict()==a.get_region(4,3).to_dict()

def test_disturbance_event_delay_and_bounds():
    p=Disturbance(1,1,0,'pathogen',128,256)
    events=radial_events(p)
    assert {(e['x'],e['y'],e['day']) for e in events}.issuperset({(1,1,0),(2,1,1),(3,1,2)})
    w=World(1);w.schedule_disturbance(p)
    w.advance_calendar(5)
    assert w.get_region(2,1).ecology.pathogen_load>=0
    w2=World(1);w2.advance_calendar(10)
    with pytest.raises(ValueError):w2.schedule_disturbance(p)

def test_fracture_preserves_rotation_and_rigid_velocity_field():
    w=World(42)
    g=VoxelSolid.block([.2,.2,.2],.02,'flint')
    q=np.array([np.sqrt(.5),0,0,np.sqrt(.5)])
    b=Body('rotating',position=[2.,2.,2.],velocity=[1,2,3],
           angular_velocity=[0,0,2],orientation=q,charge=10.,material='flint')
    w.add_body(b,solid=g)
    prior_mass=b.mass;prior_p=b.mass*b.velocity.copy()
    ids=w.fracture('rotating',[0,0,0],[1,0,0],1e12)
    assert len(ids)==2
    children=[w.mechanics.bodies[i] for i in ids]
    assert sum(x.mass for x in children)==pytest.approx(prior_mass)
    assert sum(x.charge for x in children)==pytest.approx(10.)
    assert all(np.allclose(x.orientation,q) and np.allclose(x.angular_velocity,[0,0,2]) for x in children)
    momentum=sum((c.mass*c.velocity for c in children),start=np.zeros(3))
    assert np.allclose(momentum,prior_p,atol=1e-10)
