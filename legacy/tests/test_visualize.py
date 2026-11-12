from pathlib import Path
import math
import pytest
from systema.i_integration.scene import create_demo

def test_glb_export(tmp_path):
    trimesh=pytest.importorskip('trimesh')
    from systema.i_integration.visualize import export_glb
    sim=create_demo()
    sim.world.mechanics.bodies['wood'].orientation[:]=[math.cos(math.pi/8),0,0,math.sin(math.pi/8)]
    path=tmp_path/'demo.glb'
    export_glb(sim.world,path)
    assert path.exists() and path.stat().st_size>1000
    scene=trimesh.load(path)
    assert len(scene.geometry)>5
    pose,mesh=scene.graph['wood']
    vertices=trimesh.transform_points(scene.geometry[mesh].vertices,pose)
    assert vertices[:,0].max()-vertices[:,0].min()==pytest.approx(math.sqrt(.5),abs=1e-5)
