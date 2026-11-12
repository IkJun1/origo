import numpy as np
# CPU baseline file: CPU deformable surface and paired impulse; Chrono counterparts are the tests/test_k0*_chrono_*.py files.
import pytest
from systema.s_solids.dynamic_fem import DynamicTetSolid
from systema.s_solids.fem import TetModel
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body


def test_deformed_surface_impulse_momentum_and_rejection():
    solid=DynamicTetSolid(TetModel.cube(1,1,1,.1),1e6,.2,1000.)
    shift=np.array([.02,.03,.04])
    solid.set_initial_state(displacement_m=shift)
    p=solid.node_position_local_m[0].copy()
    before=solid.linear_momentum_n_s.copy()
    solid.apply_surface_impulse(p,[.01,.02,.03],deformed_surface=True)
    assert np.allclose(solid.linear_momentum_n_s-before,[.01,.02,.03],atol=1e-13)
    snapshot=solid.velocity_m_s.copy()
    with pytest.raises(ValueError,match='outside'):
        solid.apply_surface_impulse(p,[.01,0,0])
    assert np.array_equal(snapshot,solid.velocity_m_s)


def test_world_rejects_stale_deformable_surface_revision():
    world=World(mechanics='cpu')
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


from systema.s_solids.dynamic_fem import DeformedSurface
from systema.i_integration.interfaces import BodyPort
from systema.o_optics.optics import Camera, cast_triangle_rays


def free_cube():
    return DynamicTetSolid(TetModel.cube(1,1,1,.1),1e6,.2,1000.)


def fixed_cube():
    mesh=TetModel.cube(2,1,1,.1)
    return DynamicTetSolid(mesh,1e6,.2,1000.,np.flatnonzero(mesh.xyz[:,0]==0.))


def test_nodal_state_cannot_be_written_outside_the_owner():
    solid=free_cube()
    u=solid.displacement_m.copy();v=solid.velocity_m_s.copy()
    with pytest.raises(ValueError,match='read-only'):
        solid.displacement_m[:]=.01
    with pytest.raises(ValueError,match='read-only'):
        solid.velocity_m_s[0,0]=1.
    with pytest.raises(AttributeError):
        solid.displacement_m=u+.01
    with pytest.raises(AttributeError):
        solid.velocity_m_s=v+1.
    assert np.array_equal(solid.displacement_m,u) and np.array_equal(solid.velocity_m_s,v)
    assert solid.geometry_revision==0


def test_initial_state_is_validated_and_only_settable_before_dynamics():
    solid=fixed_cube()
    tip=np.flatnonzero(solid.mesh.xyz[:,0]==.2)
    bad=[dict(displacement_m=np.full_like(solid.mesh.xyz,.001)),        # moves fixed nodes
         dict(displacement_m=np.where(np.arange(len(solid.mesh.xyz))[:,None]==tip[0],[.05,0,0],0.)),  # strain>0.08
         dict(velocity_m_s=np.full_like(solid.mesh.xyz,np.nan)),
         dict(velocity_m_s=np.zeros((2,3)))]
    for kwargs in bad:
        with pytest.raises(ValueError):
            solid.set_initial_state(**kwargs)
        assert not solid.displacement_m.any() and not solid.velocity_m_s.any()
        assert solid.geometry_revision==0
    v=np.zeros_like(solid.mesh.xyz);v[tip,2]=.01
    solid.set_initial_state(velocity_m_s=v)
    assert solid.geometry_revision==0                    # velocity is not geometry
    u=np.zeros_like(solid.mesh.xyz);u[tip,2]=.001
    solid.set_initial_state(displacement_m=u)
    assert solid.geometry_revision==1
    assert np.array_equal(solid.velocity_m_s,v)
    solid.step(solid.max_dt_s*.5)
    with pytest.raises(RuntimeError,match='before any dynamics'):
        solid.set_initial_state(velocity_m_s=0.)


def test_revision_advances_only_when_node_positions_change_and_persists():
    solid=free_cube()
    solid.step(solid.max_dt_s*.5)                         # at rest: positions unchanged
    assert solid.geometry_revision==0 and solid.steps==1
    solid.apply_surface_impulse(solid.mesh.xyz[0],[.001,0,0])
    assert solid.geometry_revision==0                    # impulse changes velocity only
    solid.step(solid.max_dt_s*.5)
    assert solid.geometry_revision==1
    data=solid.to_dict()
    assert DynamicTetSolid.from_dict(data).geometry_revision==1
    legacy=dict(data,version=1);legacy.pop('geometry_revision')
    restored=DynamicTetSolid.from_dict(legacy)
    assert restored.geometry_revision==restored.steps==2
    assert np.array_equal(restored.displacement_m,solid.displacement_m)


def test_surface_is_cached_per_revision_and_immutable():
    solid=free_cube()
    first=solid.surface()
    assert isinstance(first,DeformedSurface) and first is solid.surface()
    assert first.triangles.shape==(12,3)                 # 6 cube faces x 2 triangles
    assert np.array_equal(first.vertices_m,solid.node_position_local_m)
    with pytest.raises(ValueError,match='read-only'):
        first.vertices_m[0,0]=1.
    with pytest.raises(ValueError,match='read-only'):
        first.triangles[0,0]=1
    frozen=first.vertices_m.copy()
    solid.apply_surface_impulse(solid.mesh.xyz[0],[.001,0,0])
    assert solid.surface() is first                      # no geometry change, no invalidation
    solid.step(solid.max_dt_s*.5)
    second=solid.surface()
    assert second is not first and second.revision==first.revision+1
    assert np.array_equal(first.vertices_m,frozen)      # older consumers keep their revision
    assert np.array_equal(second.vertices_m,solid.node_position_local_m)


def test_world_surface_follows_revision_and_survives_rigid_rollback(monkeypatch):
    world=World(mechanics='cpu')
    solid=free_cube()
    solid.set_initial_state(velocity_m_s=[.01,0,0])
    origin=np.array([64.,64.,1.])
    world.add_deformable('beam',solid,origin)
    world.add_body(Body('ball',(66.,64.,3.)))
    surface=world.deformable_surface('beam')
    assert surface.revision==world.deformable_geometry_revision('beam')
    assert np.array_equal(surface.vertices_m,origin+solid.node_position_local_m)
    original=world.mechanics.step

    def fail(dt,substeps=1):
        original(dt,substeps=substeps)
        raise RuntimeError('injected failure')

    monkeypatch.setattr(world.mechanics,'step',fail)
    with pytest.raises(RuntimeError,match='injected'):
        world.step_mechanics(.001)
    after_failure=world.deformable_surface('beam')
    assert after_failure.revision==surface.revision
    assert np.array_equal(after_failure.vertices_m,surface.vertices_m)
    monkeypatch.setattr(world.mechanics,'step',original)
    world.step_mechanics(.001)
    moved=world.deformable_surface('beam')
    assert moved.revision>surface.revision
    assert np.allclose(moved.vertices_m-surface.vertices_m,[.001*.01,0,0],atol=1e-15)


def test_triangle_rays_hit_the_current_revision_exactly():
    solid=free_cube()
    origin=np.array([64.,64.,1.])
    world=World(mechanics='cpu')
    world.add_deformable('block',solid,origin)
    eye=np.array([64.05,63.,1.05])
    ray=np.array([[0.,1.,0.]])
    surface=world.deformable_surface('block')
    t,n=cast_triangle_rays(eye,ray,surface.vertices_m,surface.triangles)
    assert abs(t[0]-1.)<1e-12 and np.allclose(n[0],[0,-1,0])
    solid.set_initial_state(displacement_m=[0.,.01,0.])
    shifted=world.deformable_surface('block')
    t,_=cast_triangle_rays(eye,ray,shifted.vertices_m,shifted.triangles)
    assert abs(t[0]-1.01)<1e-12
    t,_=cast_triangle_rays(eye,np.array([[0.,-1.,0.]]),shifted.vertices_m,shifted.triangles)
    assert np.isinf(t[0])


def test_camera_and_body_sensor_render_the_deformable_surface():
    world=World(mechanics='cpu')
    solid=free_cube()
    world.add_deformable('block',solid,[64.,64.,1.])
    world.add_body(Body('eye',(64.05,62.,1.05),radius=.05))
    camera=Camera((64.05,63.,1.05),(64.05,65.,1.05),fov=20,width=9,height=9)
    terrain=dict(terrain=world.terrain,geometry=world.geometry)
    bodies=list(world.mechanics.bodies.values())
    hidden=camera.render(bodies,world.mechanics.ground_z,**terrain)
    seen=camera.render(bodies,world.mechanics.ground_z,surfaces=world.deformable_surfaces(),**terrain)
    centre=seen[4,4]
    assert not np.array_equal(centre,hidden[4,4])
    assert centre[0]==centre[1]==centre[2]               # neutral deformable colour
    frame=BodyPort(world,'eye').observe(camera)
    assert np.array_equal(frame.rgb,seen)
