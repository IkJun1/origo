"""F1: world-level single-owner deformable registration, stepping and replay.

CPU baseline file: the CPU explicit deformable owner has no rigid contact; on Chrono the same owner is
integrated by Chrono FEA with automatic contact (tests/test_k03_chrono_fea.py).
"""
import copy
import json
import numpy as np
import pytest
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.s_solids.fem import TetModel
from systema.s_solids.dynamic_fem import DynamicTetSolid
from systema.connections.coupling import CoupledSimulator


def solid():
    mesh=TetModel.cube(1,1,1,.1)
    nodes=np.flatnonzero(np.isclose(mesh.xyz[:,0],0.))
    return DynamicTetSolid(mesh,1e6,.2,1000.,nodes)


def test_deformable_is_the_sole_mass_and_elasticity_owner():
    world=World(mechanics='cpu')
    elastic=world.add_deformable('beam',solid(),[64,64,1])
    assert 'beam' not in world.mechanics.bodies
    assert 'beam' not in world.geometry
    assert elastic.node_mass_kg.sum()==pytest.approx(1.)
    assert np.allclose(world.deformable_world_vertices('beam')[0],
                       np.array([64.,64.,1.])+elastic.mesh.xyz[0])
    with pytest.raises(ValueError,match='duplicate mass'):
        world.add_body(Body('beam',(64.,64.,1.)))
    with pytest.raises(ValueError,match='already owned'):
        world.add_deformable('beam',solid(),[64,64,1])
    with pytest.raises(ValueError,match='same deformable solver'):
        world.add_deformable('another_beam',elastic,[65,64,1])
    other=World(mechanics='cpu')
    other.add_body(Body('block',(64.,64.,1.)))
    with pytest.raises(ValueError,match='already owned'):
        other.add_deformable('block',solid(),[64,64,1.])


def test_deformable_only_world_advances_time_and_persistent_node_shape():
    world=World(mechanics='cpu')
    elastic=solid()
    elastic.apply_surface_impulse([.1,.05,.05],[0,0,.0001])
    world.add_deformable('beam',elastic,[64,64,1],material='rubber')
    clock=world.time
    before=world.deformable_world_vertices('beam')
    world.advance(.001,physics_step=.001)
    assert world.time==pytest.approx(clock+.001)
    assert elastic is world.deformables['beam']  # reference identity is retained
    assert elastic.elapsed_s==pytest.approx(.001)
    assert not np.array_equal(world.deformable_world_vertices('beam'),before)
    assert world.deformables['beam'].elastic_energy_j>0
    assert 'beam' not in world.mechanics.bodies


def test_world_snapshot_replay_and_coupled_snapshot_preserve_sole_owner():
    world=World(mechanics='cpu')
    elastic=solid()
    elastic.apply_surface_impulse([.1,.05,.05],[0,0,.0001])
    world.add_deformable('beam',elastic,[64,64,1])
    world.advance(.0005,physics_step=.0005)
    saved=json.loads(json.dumps(world.to_dict()))
    restored=World.from_dict(saved)
    assert restored.to_dict()==saved
    for _ in range(10):
        world.advance(.0002,physics_step=.0002)
        restored.advance(.0002,physics_step=.0002)
    assert restored.to_dict()==world.to_dict()
    coupled=CoupledSimulator.from_dict(CoupledSimulator(world).to_dict())
    assert coupled.world.to_dict()==world.to_dict()


def test_mixed_independent_rigid_and_deformable_step_keeps_id_isolation():
    world=World(mechanics='cpu')
    elastic=solid()
    elastic.apply_surface_impulse([.1,.05,.05],[0,0,.0001])
    world.add_deformable('beam',elastic,[64,64,2],material='rubber')
    rigid=world.add_body(Body('tool',(65.,64.,3.),velocity=(1,0,0)))
    start=rigid.position.copy()
    world.advance(.001,physics_step=.001)
    assert np.linalg.norm(rigid.position-start)>0
    assert world.deformables['beam'].elapsed_s==pytest.approx(.001)
    assert 'beam' not in world.mechanics.bodies
    assert 'beam' not in world.geometry


def test_invalid_deformable_candidate_leaves_world_time_and_rigid_unchanged():
    world=World(mechanics='cpu')
    elastic=solid()
    elastic.apply_surface_impulse([.1,.05,.05],[0,0,50.])
    world.add_deformable('beam',elastic,[64,64,1],material='rubber')
    ball=world.add_body(Body('ball',(65.,64.,3.),velocity=(1,0,0)))
    snapshot=world.to_dict()
    old_body=ball.position.copy()
    with pytest.raises(ValueError,match='small-strain'):
        world.step_mechanics(elastic.max_dt_s*.1)
    assert world.to_dict()==snapshot
    assert np.array_equal(ball.position,old_body)
    assert world.time==0.


@pytest.mark.parametrize('clock', ['fast', 'calendar'])
def test_active_deformable_cannot_be_silently_frozen_by_background_clock(clock):
    world=World(mechanics='cpu')
    world.add_deformable('beam',solid(),[64,64,1])
    old=world.to_dict()
    with pytest.raises(ValueError):
        if clock=='fast':world.advance(86400.,fast_background=True)
        else:world.advance_calendar(1)
    assert world.to_dict()==old


def test_duplicate_physics_owner_in_snapshot_is_rejected():
    world=World(mechanics='cpu')
    world.add_deformable('beam',solid(),[64,64,1])
    data=copy.deepcopy(world.to_dict())
    other=World(mechanics='cpu')
    other.add_body(Body('beam',(64.,64.,1.)))
    data['mechanics']=other.to_dict()['mechanics']
    with pytest.raises(ValueError,match='already owned'):
        World.from_dict(data)


def test_invalid_origin_and_direct_mechanics_bypass_are_detected():
    world=World(mechanics='cpu')
    for origin in ([np.nan,64.,1.],[64.,64.],[-1.,64.,1.]):
        with pytest.raises(ValueError):
            world.add_deformable('beam',solid(),origin)
    world.add_deformable('beam',solid(),[64,64,1])
    world.mechanics.add(Body('beam',(64.,64.,1.)))
    with pytest.raises(RuntimeError,match='overlap'):
        world.step_mechanics(.0001)
    with pytest.raises(RuntimeError,match='overlap'):
        world.to_dict()


def test_native_backend_rejected_before_factory_side_effects():
    world=World(mechanics='cpu')
    world.add_deformable('beam',solid(),[64,64,1])
    calls=[]
    before=world.to_dict()
    with pytest.raises(ValueError,match='catalog material'):   # Chrono FEA needs the contact material
        world.use_native_mechanics(factory=lambda *args,**kwargs: calls.append(1))
    assert calls==[]
    assert world.mechanics_backend=='cpu'
    assert world.to_dict()==before


def test_partial_rigid_solver_failure_rolls_back_all_world_mechanics(monkeypatch):
    world=World(mechanics='cpu')
    elastic=solid()
    world.add_deformable('beam',elastic,[64,64,1])
    body=world.add_body(Body('ball',(65.,64.,3.),velocity=(1,0,0)))
    before=world.to_dict()
    original=world.mechanics.step

    def fail_after_mutation(dt,substeps=1):
        original(dt,substeps=substeps)
        body.position[:]=[12.,13.,14.]
        body.force[:]=[1.,2.,3.]
        world.mechanics.contact_dissipation_j+=42.
        world.mechanics.last_contacts.append('corrupted')
        raise RuntimeError('injected failure')

    monkeypatch.setattr(world.mechanics,'step',fail_after_mutation)
    with pytest.raises(RuntimeError,match='injected failure'):
        world.step_mechanics(.0001)
    assert world.to_dict()==before
    assert world.mechanics.bodies['ball'] is body
    assert world.deformables['beam'] is elastic
    assert world.mechanics.last_contacts==[]
    assert np.array_equal(body.position,[65.,64.,3.])
    assert world.time==0.


def test_explicit_paired_impulse_preserves_total_linear_momentum():
    world=World(mechanics='cpu')
    elastic=DynamicTetSolid(TetModel.cube(1,1,1,.1),1e6,.2,1000.)
    world.add_deformable('beam',elastic,[64.,64.,1.])
    point=np.array([64.,64.,1.]) + elastic.mesh.xyz[0]
    rigid=world.add_body(Body('tool',point,mass=2.,velocity=(.1,0.,0.)))
    before=rigid.mass*rigid.velocity+elastic.linear_momentum_n_s
    result=world.apply_paired_deformable_impulse('tool','beam',point,[.002,0,0])
    after=rigid.mass*rigid.velocity+elastic.linear_momentum_n_s
    assert np.allclose(after,before,atol=1e-14)
    assert result['support_impulse_n_s']==pytest.approx([0.,0.,0.])
    assert result['unresolved_contact_energy_delta_j']==pytest.approx(
        result['rigid_kinetic_delta_j']+result['deformable_kinetic_delta_j'])
    assert world.to_dict()==World.from_dict(world.to_dict()).to_dict()


def test_invalid_paired_impulse_does_not_mutate_owners():
    world=World(mechanics='cpu')
    elastic=DynamicTetSolid(TetModel.cube(1,1,1,.1),1e6,.2,1000.)
    world.add_deformable('beam',elastic,[64.,64.,1.])
    rigid=world.add_body(Body('tool',(64.05,64.05,1.05),mass=2.))
    before=world.to_dict()
    with pytest.raises(ValueError,match='FEM boundary'):
        world.apply_paired_deformable_impulse('tool','beam',[64.05,64.05,1.05],[.002,0,0])
    assert world.to_dict()==before
    with pytest.raises(ValueError,match='FEM boundary'):
        world.apply_paired_deformable_impulse('tool','beam',[64.3,64.3,1.3],[.002,0,0])
    assert world.to_dict()==before


def test_off_center_paired_impulse_conserves_total_angular_momentum():
    world=World(mechanics='cpu')
    elastic=DynamicTetSolid(TetModel.cube(1,1,1,.1),1e6,.2,1000.)
    origin=np.array([64.,64.,1.])
    world.add_deformable('beam',elastic,origin)
    point=origin+elastic.mesh.xyz[0]
    rigid=world.add_body(Body('tool',point+[.0,.15,0.],mass=2.,radius=.2,
                              velocity=(.1,.0,.0),angular_velocity=(0.,0.,.4)))
    def angular():
        x=origin+elastic.node_position_local_m
        return (np.cross(rigid.position,rigid.mass*rigid.velocity)+
                rigid.inertia_world@rigid.angular_velocity+
                np.sum(np.cross(x,elastic.node_mass_kg[:,None]*elastic.velocity_m_s),axis=0))
    before=angular()
    result=world.apply_paired_deformable_impulse('tool','beam',point,[.002,0,0])
    assert np.allclose(angular(),before,atol=1e-12)
    assert rigid.angular_velocity[2]!=pytest.approx(.4)
    assert result['support_impulse_n_s']==pytest.approx([0,0,0])
    assert World.from_dict(world.to_dict()).to_dict()==world.to_dict()


def test_off_center_impulse_overflow_rejected_without_mutation():
    world=World(mechanics='cpu')
    elastic=DynamicTetSolid(TetModel.cube(1,1,1,.1),1e6,.2,1000.)
    world.add_deformable('beam',elastic,[64,64,1])
    point=np.array([64,64,1])+elastic.mesh.xyz[0]
    world.add_body(Body('tool',point+[0,.15,0],mass=2.,radius=.2))
    saved=world.to_dict()
    with pytest.raises(ValueError):
        world.apply_paired_deformable_impulse('tool','beam',point,[float('inf'),0,0])
    assert world.to_dict()==saved
