from pathlib import Path
import pytest
from systema.scene import create_demo

def test_glb_export(tmp_path):
    trimesh=pytest.importorskip('trimesh')
    from systema.visualize import export_glb
    sim=create_demo()
    path=tmp_path/'demo.glb'
    export_glb(sim.world,path)
    assert path.exists() and path.stat().st_size>1000
    scene=trimesh.load(path)
    assert len(scene.geometry)>5
