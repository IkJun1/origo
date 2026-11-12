"""Physical invariants across heterogeneous volume, wear and geometry topology."""
from __future__ import annotations
import json
import numpy as np
import pytest
from systema.m_matter.geometry import VoxelSolid
from systema.m_matter.materials import get_material
from systema.k_mechanics.mechanics import Body,DistanceJoint
from systema.vec import v3
from systema.w_world.world import World
from systema.k_mechanics.voxel_contacts import rotation_matrix


def composite():
    grid=np.empty((5,1,1),dtype=object)
    grid[:,0,0]=['wood','wood','wood','wood','iron']
    return VoxelSolid.from_material_grid(grid,.1)


def test_mass_and_com_account_for_material_densities():
    s=composite()
    m,c,I=s.mass_properties()
    iron=.001*get_material('iron').density
    wood=.004*get_material('wood').density
    assert m==pytest.approx(iron+wood)
    assert c[0] > .1  # heavy last voxel shifts COM to the right
    assert np.linalg.eigvalsh(I).min()>0
    assert s.mass_by_material()['iron']==pytest.approx(iron)
    assert s.mass_by_material()['wood']==pytest.approx(wood)
    assert s.material_near([.2,0,0])=='iron'


def test_invalid_palette_or_label_rejected():
    s=composite()
    with pytest.raises(ValueError,match='read-only'):
        s.material_labels[0,0,0]=88
    corrupt=s.to_dict()
    corrupt['occupied_material_labels'][0]=88
    with pytest.raises(ValueError):
        VoxelSolid.from_dict(corrupt)
    with pytest.raises(ValueError):
        VoxelSolid.from_material_grid(np.array([[['unobtanium']]],dtype=object),.1)


def test_composite_sparse_snapshot_and_mass_properties():
    s=composite()
    j=json.loads(json.dumps(s.to_dict()))
    back=VoxelSolid.from_dict(j)
    assert back.material_palette==s.material_palette
    assert back.mass_by_material()==pytest.approx(s.mass_by_material())
    assert np.allclose(back.mass_properties()[2],s.mass_properties()[2])
    assert back.to_surface_mesh(with_materials=True)[2].count('iron')==10


def test_multimaterial_fracture_preserves_inventory():
    s=composite()
    baseline=s.mass_by_material()
    pieces=s.slice_plane([0,0,0],[1,0,0],1e12)
    assert len(pieces)==2
    assert sum(p.mass for p in pieces)==pytest.approx(sum(baseline.values()))
    assert {key:sum(p.mass_by_material().get(key,0) for p in pieces) for key in baseline}==pytest.approx(baseline)


def test_composite_wear_preserves_material_specific_debris():
    w=World();s=composite()
    w.add_body(Body('composite',[3,3,3],material='wood'),s)
    before=s.mass_by_material()
    iron_center=s.positions()[-1].copy()
    removed=w.engrave('composite',iron_center,.06,1e14,'iron')
    assert removed>0
    assert w.debris['iron']['mass_kg']>0
    assert 'wood' not in w.debris
    assert s.mass_by_material()['wood']==pytest.approx(before['wood'])
    assert w.debris['iron']['mass_kg']+sum(v.mass for v in w.geometry.values())==pytest.approx(sum(before.values()))


def test_contact_material_is_selected_from_local_voxel_surface():
    w=World();w.mechanics.gravity=v3();w.mechanics.ground_z=-100
    b=w.add_body(Body('hybrid',v3(2,2,2),material='wood',static=True),composite())
    # Material at each end is different even though the whole body has one fallback tag.
    local_positions=w.geometry['hybrid'].positions()
    wood_pos=b.position+rotation_matrix(b.orientation)@local_positions[0]
    iron_pos=b.position+rotation_matrix(b.orientation)@local_positions[-1]
    assert w.mechanics.contact_material(b,wood_pos)=='wood'
    assert w.mechanics.contact_material(b,iron_pos)=='iron'
    s=w.add_body(Body('ball',iron_pos+v3(.07,.05,0),velocity=v3(-.8,0,0),radius=.07,mass=1,material='granite'))
    w.mechanics.step(.001)
    assert any(c.material_a=='iron' for c in w.mechanics.last_contacts if c.a=='hybrid')


def test_split_disconnected_preserves_com_rotation_and_linear_momentum():
    cells=np.ones((5,1,1),bool)
    grid=np.empty((5,1,1),dtype=object)
    grid[:,0,0]=['wood','wood','wood','iron','iron']
    s=VoxelSolid.from_material_grid(grid,.1)
    # Manually remove bridge voxel before registering the shape.
    cells=s.cells.copy();cells[2,0,0]=False;s.edit(cells=cells)
    w=World();b=w.add_body(Body('beam',v3(3,3,3),v3(.5,.8,.1),material='wood',
                               angular_velocity=v3(0,0,4),charge=3.),s)
    before_p=b.mass*b.velocity.copy()
    before_cells=np.sort(np.round((s.positions()@rotation_matrix(b.orientation).T)+b.position,8),axis=0)
    w.add_body(Body('fixture',v3(4,3,3),static=True))
    w.mechanics.joint(DistanceJoint('beam','fixture',1.))
    ids=w.split_disconnected('beam')
    assert len(ids)==2
    assert 'beam' not in w.geometry and 'beam' not in w.mechanics.bodies
    assert not w.mechanics.joints
    assert np.allclose(sum((w.mechanics.bodies[i].mass*w.mechanics.bodies[i].velocity for i in ids),start=v3()),before_p)
    after=np.vstack([w.geometry[i].positions()@rotation_matrix(w.mechanics.bodies[i].orientation).T +
                     w.mechanics.bodies[i].position for i in ids])
    assert np.allclose(np.sort(np.round(after,8),axis=0),before_cells)
    assert sum(w.mechanics.bodies[i].charge for i in ids)==pytest.approx(3.)
    r=World.from_dict(w.to_dict())
    assert all(i in r.mechanics.voxel_shapes for i in ids)


def test_connected_solid_split_is_noop():
    w=World();w.add_body(Body('cube',[2,2,2],material='wood'),VoxelSolid.block([.2,.2,.2],.1,'wood'))
    assert w.split_disconnected('cube')==[]
    assert list(w.mechanics.bodies)==['cube']


def test_engrave_auto_split_and_debris_mass_and_momentum():
    grid=np.empty((5,1,1),dtype=object);grid[:]='wood'
    s=VoxelSolid.from_material_grid(grid,.1)
    w=World();b=w.add_body(Body('stick',[3,3,3],v3(1,1,1),material='wood',angular_velocity=v3(0,0,2)),s)
    old_m=b.mass;old_p=b.mass*b.velocity.copy()
    removed=w.engrave('stick',[0,0,0],.06,1e13,'iron',split_disconnected=True)
    children=[key for key in w.geometry if key.startswith('stick_fragment')]
    assert len(children)==2
    assert removed>0 and 'stick' not in w.mechanics.bodies
    mass_after=sum(w.geometry[k].mass for k in children)+sum(v['mass_kg'] for v in w.debris.values())
    momentum_after=sum((w.mechanics.bodies[k].mass*w.mechanics.bodies[k].velocity for k in children),start=v3())
    momentum_after+=np.asarray(w.debris['wood']['momentum_kg_m_s'])
    assert mass_after==pytest.approx(old_m)
    assert np.allclose(momentum_after,old_p,atol=1e-10)
    assert any(event['type']=='topology_split' for event in w.log)


def test_legacy_unlabelled_solid_and_new_composite_share_snapshot_format():
    w=World();w.add_body(Body('old',[2,2,2],material='wood'),VoxelSolid.block([.2,.2,.2],.1,'wood'))
    w.add_body(Body('new',[4,2,2],material='wood'),composite())
    recovered=World.from_dict(json.loads(json.dumps(w.to_dict())))
    assert recovered.geometry['old'].material_labels is None
    assert recovered.geometry['new'].material_palette is not None
    assert recovered.mechanics.bodies['new'].mass==pytest.approx(w.mechanics.bodies['new'].mass)


def test_composite_integration_demo_and_native_mesh_contract(tmp_path):
    from systema.i_integration.demos.composite_demo import run
    rep=run(tmp_path)
    assert rep['total_mass_residual_kg']<1e-9
    assert rep['total_linear_momentum_residual_kg_m_s']<1e-9
    assert rep['all_children_registered']
    assert (tmp_path/'engine_scene'/'engine_scene.json').exists()
    assert (tmp_path/'world.json').exists()


def test_coupled_material_owner_blocks_destruction_before_mutation():
    from systema.connections.coupling import CoupledSimulator
    grid=np.empty((5,1,1),dtype=object);grid[:]='wood'
    solid=VoxelSolid.from_material_grid(grid,.1)
    w=World();w.add_body(Body('fuel',[3,3,3],material='wood'),solid)
    sim=CoupledSimulator(w)
    sim.register_thermal('fuel')
    before=solid.to_dict()
    with pytest.raises(RuntimeError,match='orphan coupled'):
        w.engrave('fuel',solid.positions()[2],.06,1e15,'iron',split_disconnected=True)
    assert solid.to_dict()==before
    with pytest.raises(RuntimeError,match='orphan coupled'):
        w.fracture('fuel',[0,0,0],[1,0,0],1e15)
    assert solid.to_dict()==before
    assert 'fuel' in w.mechanics.bodies and 'fuel' in sim.thermal
