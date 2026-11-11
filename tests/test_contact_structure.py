"""Actual CPU contact observations drive a read-only equivalent FEM response."""
import numpy as np
import pytest

from systema.connections.coupling import CoupledSimulator
from systema.s_solids.fem import TetModel
from systema.m_matter.geometry import VoxelSolid
from systema.k_mechanics.mechanics import Body
from systema.k_mechanics.voxel_contacts import rotation_matrix
from systema.w_world.world import World


def scene(rotated=False):
    world=World(104)
    world.mechanics.gravity[:]=0.
    world.mechanics.ground_z=-100.
    orientation=(np.sqrt(.5),0.,0.,np.sqrt(.5)) if rotated else (1.,0.,0.,0.)
    beam=world.add_body(Body('beam',(64.,64.,3.),static=True,orientation=orientation),
                        solid=VoxelSolid.block((1.,.2,.2),.1,'iron'))
    rotation=rotation_matrix(beam.orientation)
    world.add_body(Body('tool',beam.position+rotation@np.array([.4,0.,.151]),
                        velocity=rotation@np.array([.8,0.,-1.]),radius=.05,mass=1.))
    model=TetModel.cube(10,2,2,.1)
    model.xyz-=np.array([.5,.1,.1])
    fixed=np.flatnonzero(np.isclose(model.xyz[:,0],-.5))
    return CoupledSimulator(world),model,fixed


@pytest.mark.parametrize('rotated,substeps', [(False,1),(False,4),(True,4)])
def test_observed_window_preserves_force_moment_and_physics(rotated,substeps):
    sim,model,fixed=scene(rotated)
    tool=sim.world.mechanics.bodies['tool']
    momentum_before=tool.mass*tool.velocity.copy()
    sim.step(.01,mechanics_substeps=substeps)
    before=sim.to_dict()
    model_before=model.xyz.copy()
    report=sim.contact_structure_response('beam',model,fixed,1e9,.2)
    rotation=rotation_matrix(sim.world.mechanics.bodies['beam'].orientation)
    expected=rotation.T@(momentum_before-tool.mass*tool.velocity)/.01
    loads=np.asarray(report['nodal_forces_local_n'])
    assert np.allclose(loads.sum(axis=0),expected,atol=1e-10,rtol=0.)
    assert abs(expected[0])>0. and expected[2]<0.
    assert report['force_balance_residual_n']<1e-8
    assert report['moment_balance_residual_n_m']<1e-8
    assert report['time_start_s']==0. and report['time_end_s']==.01
    assert report['contact_count']>=1
    assert report['equivalent_strain_energy_j']>0.
    assert report['response_kind']=='equivalent_static_window_average'
    assert report['physical_deformation_applied'] is False
    assert sim.to_dict()==before
    assert np.array_equal(model.xyz,model_before)
    assert sim.contact_structure_response('beam',model,fixed,1e9,.2)==report


def test_snapshot_restart_reobserves_same_contact_response():
    sim,model,fixed=scene()
    restored=CoupledSimulator.from_dict(sim.to_dict())
    for candidate in (sim,restored):
        candidate.step(.01,mechanics_substeps=4)
    assert sim.contact_structure_response('beam',model,fixed,1e9,.2)==restored.contact_structure_response('beam',model,fixed,1e9,.2)
    cold=CoupledSimulator.from_dict(sim.to_dict())
    with pytest.raises(RuntimeError,match='window'):
        cold.contact_structure_response('beam',model,fixed,1e9,.2)


@pytest.mark.parametrize('change', ['pose','revision','solid_revision','contacts','time','native','dynamic'])
def test_stale_or_unsupported_source_cannot_change_world(change):
    sim,model,fixed=scene()
    sim.step(.01)
    body=sim.world.mechanics.bodies['beam']
    if change=='pose':
        body.position[0]+=.1
    elif change=='revision':
        body.geometry_revision+=1
    elif change=='solid_revision':
        sim.world.geometry['beam'].revision+=1
    elif change=='contacts':
        sim.world.step_mechanics(.001)
    elif change=='time':
        sim.world.time+=.1
    elif change=='native':
        sim.world._native_runtime=object()
    else:
        body.static=False
    before=sim.to_dict()
    with pytest.raises((ValueError,RuntimeError)):
        sim.contact_structure_response('beam',model,fixed,1e9,.2)
    assert sim.to_dict()==before


def test_failed_fem_solve_and_wrong_mesh_preserve_world():
    sim,model,fixed=scene()
    sim.step(.01)
    before=sim.to_dict()
    with pytest.raises(ValueError,match='elastic'):
        sim.contact_structure_response('beam',model,fixed,np.nan,.2)
    model.xyz*=2.
    with pytest.raises(ValueError,match='volume'):
        sim.contact_structure_response('beam',model,fixed,1e9,.2)
    assert sim.to_dict()==before


def test_chunk_boundary_world_translation_keeps_local_loads_consistent():
    reference,model,fixed=scene()
    translated,_,_=scene()
    # CPU baseline: exact (1e-9 N) translation invariance; on Chrono, Bullet's ~1e-7 m contact distances
    # move these loads by ~1e-4 relative for a 64 m shift (DEV_MEMORY).
    for sim in (reference,translated):
        sim.world.use_native_mechanics('cpu')
    for body in translated.world.mechanics.bodies.values():
        body.position[0]+=64.
    for candidate in (reference,translated):
        candidate.step(.01)
    a=reference.contact_structure_response('beam',model,fixed,1e9,.2)
    b=translated.contact_structure_response('beam',model,fixed,1e9,.2)
    assert np.allclose(a['nodal_forces_local_n'],b['nodal_forces_local_n'],atol=1e-9,rtol=0.)
    assert b['moment_balance_residual_n_m']<1e-8


def test_no_contact_window_returns_zero_response_and_missing_metadata_is_rejected():
    sim,model,fixed=scene()
    sim.step(.0001)
    report=sim.contact_structure_response('beam',model,fixed,1e9,.2)
    assert report['contact_count']==0 and report['equivalent_strain_energy_j']==0.
    sim.step(.01)
    sim.world.mechanics.last_contacts[0].duration_s=None
    before=sim.to_dict()
    with pytest.raises(RuntimeError,match='metadata'):
        sim.contact_structure_response('beam',model,fixed,1e9,.2)
    assert sim.to_dict()==before
