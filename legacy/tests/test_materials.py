import numpy as np
import pytest
from systema.m_matter.materials import CATALOG,get_material
from systema.m_matter.geometry import VoxelSolid
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.vec import v3

def test_materials_valid():
    assert len(CATALOG)>=12
    assert all(m.density>0 and m.heat_capacity>0 for m in CATALOG.values())

def test_voxel_mass_properties():
    a=VoxelSolid.block((.2,.2,.2),.05,'flint')
    m,c,i=a.mass_properties()
    assert m==pytest.approx(.2**3*2600)
    assert np.linalg.norm(c)<1e-9
    assert np.linalg.eigvalsh(i).min()>0

def test_engrave_work_and_hardness():
    a=VoxelSolid.block((.3,.3,.3),.01,'wood')
    old=a.mass
    removed=a.removed_volume_ball((0,.145,0),.04,2e6,get_material('flint').hardness)
    assert 0<removed<old
    assert old-a.mass==pytest.approx(removed)
    assert a.revision==1

def test_low_energy_no_engrave():
    a=VoxelSolid.block((.3,.3,.3),.01,'granite')
    assert a.removed_volume_ball((0,.1,0),.1,.000001,get_material('wood').hardness)==0

def test_cut_preserves_mass_and_emits_two_bodies():
    w=World();sol=VoxelSolid.block((.2,.2,.2),.02,'flint')
    w.add_body(Body('rock',v3(60,60,2),radius=.15),solid=sol)
    old=w.mechanics.bodies['rock'].mass
    ids=w.fracture('rock',(0,0,0),(1,0,0),10000.)
    assert len(ids)==2
    assert sum(w.mechanics.bodies[i].mass for i in ids)==pytest.approx(old)
    assert 'rock' not in w.mechanics.bodies

def test_mesh_nonempty():
    a=VoxelSolid.block((.1,.1,.1),.05,'granite')
    v,f=a.to_surface_mesh()
    assert len(v)>0 and len(f)>=12
    assert f.max()<len(v)

def test_voxel_roundtrip():
    a=VoxelSolid.block((.2,.1,.2),.05,'wood')
    b=VoxelSolid.from_dict(a.to_dict())
    assert (a.cells==b.cells).all()

def test_fracture_updates_local_origin_and_parcel_mass():
    from systema.c_chemistry.chemistry import Mixture
    w=World();solid=VoxelSolid.block((.20,.20,.20),.02,'wood')
    w.add_body(Body('log',v3(30,30,1)),solid=solid,mixture=Mixture({'WOOD':2.0}))
    oldpos=w.mechanics.bodies['log'].position.copy()
    oldmass=w.mechanics.bodies['log'].mass
    ids=w.fracture('log',(0,0,0),(0,0,1),200.)
    assert len(ids)==2
    assert sum(w.mechanics.bodies[i].mass for i in ids)==pytest.approx(oldmass)
    assert sum(w.mixture[i].moles['WOOD'] for i in ids)==pytest.approx(2)
    assert any(np.linalg.norm(w.mechanics.bodies[i].position-oldpos)>.01 for i in ids)

def test_wear_conserves_solid_plus_debris():
    w=World();solid=VoxelSolid.block((.3,.3,.3),.01,'wood')
    w.add_body(Body('log',v3(30,30,1)),solid=solid)
    oldmass=solid.mass
    amount=w.engrave('log',(0,.145,0),.04,2e6,'flint')
    assert amount>0
    remaining=sum(v.mass for v in w.geometry.values())
    debris=sum(v['mass_kg'] for v in w.debris.values())
    assert remaining+debris==pytest.approx(oldmass)
