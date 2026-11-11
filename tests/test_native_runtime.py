"""Authoritative clock/topology contract tests (no claim of native Chrono fidelity)."""
import numpy as np
import pytest
from systema.k_mechanics.mechanics import Body, DistanceJoint
from systema.w_world.world import World
from systema.vec import v3
from systema.m_matter.geometry import VoxelSolid
from systema.connections.coupling import CoupledSimulator
from systema.k_mechanics.engines import MissingBackend


class ContractBackend:
    """Deterministic stand-in used ONLY to verify host/native state ownership."""
    supports_voxels = True
    supports_joints = False

    def __init__(self, world):
        self.data = {k: dict(position=b.position.copy(),velocity=b.velocity.copy(),
                             angular_velocity=b.angular_velocity.copy(),
                             orientation=b.orientation.copy(),mass=b.mass,static=b.static)
                     for k,b in world.mechanics.bodies.items()}
        self.calls = []

    def step(self, dt, loads, substeps):
        self.calls.append((dt, substeps, {k:(f.copy(),t.copy()) for k,(f,t) in loads.items()}))
        h=dt/substeps
        for _ in range(substeps):
            for k,b in self.data.items():
                if b['static']:
                    continue
                force, torque = loads[k]
                b['velocity'] += force / b['mass'] * h
                b['position'] += b['velocity'] * h
                b['angular_velocity'] += torque * h

    def states(self):
        return self.data


def world_with_sphere():
    w=World(mechanics='cpu');w.mechanics.gravity=v3();w.mechanics.ground_z=-50
    b=w.add_body(Body('a',[3,3,3],velocity=v3(.5,0,0),mass=2))
    return w,b


def test_native_backend_is_authoritative_and_external_force_spans_substeps():
    w,b=world_with_sphere();built=[]
    def factory(world):
        engine=ContractBackend(world); built.append(engine);return engine
    w.use_native_mechanics(factory=factory)
    b.force[:]=v3(4,0,0);b.torque[:]=v3(0,0,5)
    w.advance(.1,physics_step=.1)
    assert b.velocity[0]==pytest.approx(.7)
    assert b.position[0]==pytest.approx(3.07)
    assert b.angular_velocity[2]==pytest.approx(.5)
    assert np.array_equal(b.force,v3()) and np.array_equal(b.torque,v3())
    assert w._native_runtime.step_count==1
    assert len(built)==1
    assert w.mechanics_backend=='chrono'
    w.use_native_mechanics('cpu')
    assert w.mechanics_backend=='cpu'


def test_native_body_add_delete_and_physical_state_edit_rebuild_backend():
    w,b=world_with_sphere(); built=[]
    w.use_native_mechanics(factory=lambda world: built.append(ContractBackend(world)) or built[-1])
    assert len(built)==1
    w.step_mechanics(.01)
    w.step_mechanics(.01)
    assert len(built)==1
    w.add_body(Body('new',[5,3,3],mass=3))
    w.step_mechanics(.01)
    assert len(built)==2 and set(built[-1].data)=={'a','new'}
    w.mechanics.remove('new')
    w.step_mechanics(.01)
    assert len(built)==3 and set(built[-1].data)=={'a'}
    w.mechanics.bodies['a'].position[0]+=1.
    w.step_mechanics(.01)
    assert len(built)==4
    assert w.mechanics.bodies['a'].position[0]>4
    w.mechanics.gravity=v3(0,0,-1)
    w.step_mechanics(.01)
    assert len(built)==5


def test_native_topology_splits_rebuild_without_stale_body_ids():
    w=World(mechanics='cpu');w.mechanics.gravity=v3();w.mechanics.ground_z=-50
    cells=np.ones((5,1,1),bool);cells[2,0,0]=False
    solid=VoxelSolid(cells,.1,v3(-.25,-.05,-.05),'wood')
    w.add_body(Body('beam',[3,3,3],velocity=v3(.2,0,0),material='wood'),solid)
    built=[]
    w.use_native_mechanics(factory=lambda world: built.append(ContractBackend(world)) or built[-1])
    w.step_mechanics(.005)
    children=w.split_disconnected('beam')
    assert len(children)==2
    w.step_mechanics(.005)
    assert len(built)==2
    assert set(built[0].data)=={'beam'}
    assert set(built[1].data)==set(children)
    assert 'beam' not in w.mechanics.bodies
    assert set(w._native_runtime.sync.accepted_ids)==set(children)


def test_reject_unsupported_voxel_and_joint_without_sphere_fallback():
    w=World(mechanics='cpu');w.add_body(Body('cube',[3,3,3],material='wood'),VoxelSolid.block([.2,.2,.2],.1,'wood'))
    factory=lambda world: type('NoVoxelBackend',(ContractBackend,),{'supports_voxels':False})(world)
    with pytest.raises(MissingBackend,match='voxel'):
        w.use_native_mechanics(factory=factory)
    assert w.mechanics_backend=='cpu'
    w=World(mechanics='cpu');w.add_body(Body('a',[3,3,3]));w.add_body(Body('b',[4,3,3]))
    w.mechanics.joint(DistanceJoint('a','b',1))
    with pytest.raises(MissingBackend,match='joints'):
        w.use_native_mechanics(factory=ContractBackend)
    assert w.mechanics_backend=='cpu'


def test_native_rejects_incomplete_or_nonfinite_states_without_partial_world_update():
    w,b=world_with_sphere();before=b.position.copy()
    class Bad(ContractBackend):
        def states(self):
            d=super().states();d['a']['velocity']=v3(float('nan'),0,0);return d
    w.use_native_mechanics(factory=Bad)
    with pytest.raises(ValueError,match='native invalid velocity'):
        w.step_mechanics(.02)
    assert np.array_equal(b.position,before)
    assert w._native_runtime.backend is None
    assert w._native_runtime.step_count==0


def test_coupled_solver_fails_before_any_mutation_when_native_contacts_unavailable():
    w,b=world_with_sphere();w.use_native_mechanics(factory=ContractBackend)
    sim=CoupledSimulator(w)
    with pytest.raises(RuntimeError,match='per-contact impulse callback'):
        sim.step(.01)
    assert w.time==0 and sim.diagnostics.steps==0


def test_native_runtime_is_not_serialized_and_requires_explicit_reenable():
    w,b=world_with_sphere();w.use_native_mechanics(factory=ContractBackend)
    saved=w.to_dict()
    assert '_native_runtime' not in saved
    restored=World.from_dict(saved)
    assert restored.mechanics_backend=='cpu'
    assert restored.mechanics.bodies['a'].position.tolist()==b.position.tolist()


def test_bad_substeps_does_not_advance_native_engine():
    w,b=world_with_sphere();w.use_native_mechanics(factory=ContractBackend)
    for v in (0,-1,1.1,True):
        with pytest.raises(ValueError,match='substeps'):
            w.step_mechanics(.1,substeps=v)
    assert w._native_runtime.step_count==0


def test_missing_actual_chrono_is_not_silently_replaced_with_cpu(monkeypatch):
    import sys
    w,b=world_with_sphere()
    monkeypatch.setitem(sys.modules, 'pychrono', None)
    with pytest.raises(MissingBackend,match='PyChrono'):
        w.use_native_mechanics('chrono')
    assert w.mechanics_backend=='cpu'


def test_native_registration_rejects_world_edit_during_transaction():
    w,b=world_with_sphere()
    def mutating_factory(world):
        world.mechanics.bodies['a'].radius += .1
        return ContractBackend(world)
    with pytest.raises(RuntimeError,match='changed during'):
        w.use_native_mechanics(factory=mutating_factory)
    assert w.mechanics_backend=='cpu'


def test_default_chrono_requires_package_for_voxel(monkeypatch):
    w=World(mechanics='cpu');w.add_body(Body('cube',[3,3,3],material='wood'),VoxelSolid.block([.2,.2,.2],.1,'wood'))
    import sys
    monkeypatch.setitem(sys.modules,'pychrono',None)
    with pytest.raises(MissingBackend,match='PyChrono'):
        w.use_native_mechanics('chrono')
    assert w.mechanics_backend=='cpu'


def test_native_step_refuses_stale_voxel_geometry_before_touching_the_engine():
    w=World(mechanics='cpu');w.mechanics.gravity=v3();built=[]
    solid=VoxelSolid.block((.3,.1,.1),.1,'granite')
    b=w.add_body(Body('plank',[3,3,3],material='granite'),solid)
    def factory(world):
        engine=ContractBackend(world); built.append(engine);return engine
    w.use_native_mechanics(factory=factory)
    cells=solid.cells.copy();cells[0]=False;solid.edit(cells=cells)
    before=w.to_dict()
    with pytest.raises(RuntimeError,match='stale geometry'):
        w.step_mechanics(.1)
    assert w.to_dict()==before and len(built)==1
    w.refresh_body_geometry('plank')
    w.step_mechanics(.1)
    assert b.mass==pytest.approx(solid.mass_properties()[0])
