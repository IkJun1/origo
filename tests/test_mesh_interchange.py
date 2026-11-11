import json,hashlib
import pytest
from systema.w_world.world import World
from systema.m_matter.geometry import VoxelSolid
from systema.k_mechanics.mechanics import Body
from systema.m_matter.mesh_interchange import export_engine_scene


def test_external_collision_mesh_export_and_manifest(tmp_path):
    w=World()
    solid=VoxelSolid.block([.1,.1,.1],.01,'flint')
    w.add_body(Body('rock',position=[1.,1.,1.],material='flint'),solid=solid)
    index=export_engine_scene(w,tmp_path)
    data=json.loads(index.read_text())
    e=data['entities'][0]
    mesh=tmp_path/e['mesh_file']
    assert mesh.exists() and e['geometry_type']=='triangle_mesh'
    assert e['mesh_sha256']==hashlib.sha256(mesh.read_bytes()).hexdigest()
    assert e['mass_kg']==pytest.approx(solid.mass)
    assert e['mesh_vertices']>0 and e['mesh_triangles']>0
    assert len(e['local_inertia_kg_m2'])==3


def test_path_traversal_safe_mesh_name(tmp_path):
    w=World();name='../evil/path'
    w.add_body(Body(name,position=[2.,2.,2.],material='wood'),solid=VoxelSolid.block([.1,.1,.1],.05,'wood'))
    data=json.loads(export_engine_scene(w,tmp_path).read_text())
    assert '..' not in data['entities'][0]['mesh_file']
    assert (tmp_path/data['entities'][0]['mesh_file']).exists()
