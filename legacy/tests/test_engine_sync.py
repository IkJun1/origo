from __future__ import annotations
import hashlib,json
import pytest
from systema.k_mechanics.engine_sync import GeometrySync
from systema.w_world.world import World
from systema.m_matter.geometry import VoxelSolid
from systema.k_mechanics.mechanics import Body
from systema.m_matter.mesh_interchange import export_engine_scene


def make_world():
    w=World()
    w.add_body(Body('part',[2,2,2],material='wood'),VoxelSolid.block([.3,.1,.1],.1,'wood'))
    return w


def test_shape_transactions_detect_add_update_remove_without_pose_noise():
    w=make_world();bridge=GeometrySync()
    updates=bridge.prepare(w)
    assert [(x.kind,x.entity_id) for x in updates]==[('add','part')]
    bridge.acknowledge(w)
    w.mechanics.bodies['part'].position[0]+=.03
    assert bridge.prepare(w)==[]
    bridge.acknowledge(w)
    w.engrave('part',(.1,0,0),.06,1e13,'iron')
    assert [(x.kind,x.entity_id) for x in bridge.prepare(w)]==[('update','part')]
    bridge.acknowledge(w)
    w.mechanics.remove('part');w.geometry.pop('part')
    assert [(x.kind,x.entity_id) for x in bridge.prepare(w)]==[('remove','part')]
    bridge.acknowledge(w)
    assert bridge.accepted_ids==()


def test_native_transaction_cannot_ack_stale_geometry():
    w=make_world();bridge=GeometrySync()
    assert len(bridge.prepare(w))==1
    with pytest.raises(RuntimeError,match='previous'):
        bridge.prepare(w)
    cells=w.geometry['part'].cells.copy();cells[0,0,0]=False;w.geometry['part'].edit(cells=cells)
    with pytest.raises(RuntimeError,match='changed during'):
        bridge.acknowledge(w)
    bridge.cancel()
    assert len(bridge.prepare(w))==1
    bridge.acknowledge(w)


def test_materialized_engine_scene_has_face_materials(tmp_path):
    from systema.m_matter.materials import get_material
    from systema.m_matter.geometry import VoxelSolid
    grid=[[['wood']],[['iron']]]
    w=World();w.add_body(Body('hybrid',[2,2,2],material='wood'),VoxelSolid.from_material_grid(grid,.1))
    path=export_engine_scene(w,tmp_path)
    e=json.loads(path.read_text())['entities'][0]
    payload=(tmp_path/e['face_materials_file']).read_bytes()
    assert e['face_materials_sha256']==hashlib.sha256(payload).hexdigest()
    materials=json.loads(payload)
    assert len(materials['face_material_ids'])==e['mesh_triangles']
    assert set(materials['palette'])=={'wood','iron'}
    assert e['material_mass_kg']['iron']==pytest.approx(.001*get_material('iron').density)
