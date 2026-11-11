"""GLB visualization of the actual sampled World ground and occupied materials."""
import numpy as np
import pytest
from systema.w_world.terrain import TerrainHeightfield
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.m_matter.geometry import VoxelSolid
from systema.m_matter.materials import get_material


def test_terrain_mesh_vertices_sample_exact_world_height():
    pytest.importorskip('trimesh')
    from systema.i_integration.visualize import build_terrain_visual_mesh
    t=TerrainHeightfield(15,cell_m=16,amplitude_m=3)
    mesh=build_terrain_visual_mesh(t,(64.,64.),8.,resolution_m=2.)
    assert mesh.vertices.shape==(81,3)
    assert len(mesh.faces)==128
    for x,y,z in mesh.vertices:
        assert z==pytest.approx(t.height(x,y),abs=1e-12)
    assert np.all(mesh.face_normals[:,2]>0)


def test_terrain_export_uses_ground_mesh_not_flat_box(tmp_path):
    trimesh=pytest.importorskip('trimesh')
    from systema.i_integration.visualize import export_glb
    w=World(18)
    w.enable_terrain(cell_m=10.,amplitude_m=3.)
    out=tmp_path/'terrain.glb'
    export_glb(w,out,focus=(64.,64.),radius=8.,include_region_vegetation=False,
               terrain_resolution_m=2.)
    assert out.stat().st_size>1000
    scene=trimesh.load(out,force='scene')
    pose,geom=scene.graph['terrain']
    vertices=trimesh.transform_points(scene.geometry[geom].vertices,pose)
    assert len(vertices)==81
    assert np.ptp(vertices[:,2])>.01
    for x,y,z in vertices:
        assert z==pytest.approx(w.terrain.height(x,y),abs=1e-5)


def test_heterogeneous_voxel_materials_keep_distinct_glb_face_colors(tmp_path):
    trimesh=pytest.importorskip('trimesh')
    from systema.i_integration.visualize import export_glb
    g=np.empty((2,1,1),dtype=object)
    g[0,0,0]='wood'
    g[1,0,0]='granite'
    solid=VoxelSolid.from_material_grid(g,.5)
    w=World(19)
    w.add_body(Body('different',(64,64,2),material='wood'),solid)
    out=tmp_path/'voxel.glb'
    export_glb(w,out,include_region_vegetation=False)
    loaded=trimesh.load(out,force='scene')
    pose,name=loaded.graph['different']
    mesh=loaded.geometry[name]
    rgb=np.asarray(mesh.visual.face_colors)[:,:3]
    colors={tuple(c) for c in rgb}
    assert get_material('wood').rgb in colors
    assert get_material('granite').rgb in colors


def test_glb_terrain_rejects_unbounded_visual_grid():
    pytest.importorskip('trimesh')
    from systema.i_integration.visualize import build_terrain_visual_mesh
    t=TerrainHeightfield(3)
    with pytest.raises(ValueError,match='exceeds'):
        build_terrain_visual_mesh(t,(0,0),200,resolution_m=.1)
