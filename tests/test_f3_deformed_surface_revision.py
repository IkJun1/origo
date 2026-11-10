import numpy as np
import pytest
from systema.dynamic_fem import DynamicTetSolid
from systema.fem import TetModel
from systema.world import World
from systema.mechanics import Body


def test_deformed_surface_impulse_momentum_and_rejection():
    solid=DynamicTetSolid(TetModel.cube(1,1,1,.1),1e6,.2,1000.)
    shift=np.array([.02,.03,.04])
    solid.displacement_m[:]=shift
    p=solid.node_position_local_m[0].copy()
    before=solid.linear_momentum_n_s.copy()
    solid.apply_surface_impulse(p,[.01,.02,.03],deformed_surface=True)
    assert np.allclose(solid.linear_momentum_n_s-before,[.01,.02,.03],atol=1e-13)
    snapshot=solid.velocity_m_s.copy()
    with pytest.raises(ValueError,match='outside'):
        solid.apply_surface_impulse(p,[.01,0,0])
    assert np.array_equal(snapshot,solid.velocity_m_s)


def test_world_rejects_stale_deformable_surface_revision():
    world=World()
    solid=DynamicTetSolid(TetModel.cube(1,1,1,.1),1e6,.2,1000.)
    origin=np.array([64.,64.,1.])
    world.add_deformable('beam',solid,origin)
    p=origin+solid.node_position_local_m[0]
    world.add_body(Body('tool',p+[0,.15,0],mass=2.,radius=.2))
    rev=world.deformable_geometry_revision('beam')
    world.apply_paired_deformable_impulse('tool','beam',p,[.002,0,0],deformed_surface=True,expected_geometry_revision=rev)
    world.step_mechanics(.00001)
    assert world.deformable_geometry_revision('beam')>rev
    before=world.to_dict()
    with pytest.raises(RuntimeError,match='stale'):
        world.apply_paired_deformable_impulse('tool','beam',p,[.002,0,0],deformed_surface=True,expected_geometry_revision=rev)
    assert world.to_dict()==before
