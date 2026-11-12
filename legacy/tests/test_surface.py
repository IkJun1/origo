import numpy as np
import pytest
from systema.m_matter.surface import SurfaceWearField
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.vec import v3

def test_local_millimeter_surface_precision_and_mass():
    f=SurfaceWearField('limestone',width_m=.05,height_m=.05,pitch_m=.001)
    assert f.removed_depth.shape==(50,50)
    m=f.scratch(0,0,.005,20000,'steel')
    assert m>0
    assert f.sample_depth(0,0)>f.sample_depth(.02,.02)
    v,faces=f.to_mesh(base_height_m=.01)
    assert v.shape[1]==3 and faces.shape[1]==3
    assert len(faces)==2*50**2

def test_surface_patch_stable_save_reload():
    w=World(4);w.add_body(Body('stone',v3(64,64,1),radius=.2,mass=30,material='limestone'))
    old=w.mechanics.bodies['stone'].mass
    moved=w.engrave_surface('stone',0,0,.004,25000.,'steel')
    restored=World.from_dict(w.to_dict())
    assert moved>0
    assert restored.surface_wear['stone'].sample_depth(0,0)>0
    assert restored.mechanics.bodies['stone'].mass+restored.debris['limestone']['mass_kg']==pytest.approx(old)
