"""Persistent dynamic tetra state, energy, stability and snapshot regressions."""
import copy
import json
import math
import numpy as np
import pytest
from scipy.linalg import eigh
from systema.s_solids.dynamic_fem import DynamicTetSolid
from systema.s_solids.fem import TetModel


def cube(*, fixed=False):
    mesh=TetModel.cube(1,1,1,.1)
    anchored=np.flatnonzero(np.isclose(mesh.xyz[:,0],0.)) if fixed else []
    return DynamicTetSolid(mesh,1e6,.2,1000.,anchored)


def test_free_translation_conserves_momentum_and_kinetic_energy():
    solid=cube()
    velocity=np.array([.005,-.003,.002])
    solid.set_initial_state(velocity_m_s=velocity)
    start_energy=solid.total_energy_j
    start_momentum=solid.linear_momentum_n_s.copy()
    dt=solid.max_dt_s*.1
    for _ in range(50):
        solid.step(dt)
    assert np.allclose(solid.displacement_m,50*dt*velocity,atol=1e-12)
    assert np.allclose(solid.linear_momentum_n_s,start_momentum,rtol=1e-9,atol=1e-12)
    assert abs(solid.total_energy_j-start_energy) < 1e-11
    assert abs(solid.numerical_energy_residual_j) < 1e-11
    assert solid.steps==50


def test_finite_impulse_causes_persistent_dynamic_motion_and_stress():
    solid=cube(fixed=True)
    before=solid.total_energy_j
    p=np.array([.1,.05,.05]); J=np.array([0.,0.,.0001])
    result=solid.apply_surface_impulse(p,J)
    assert result['impulse_work_j']>0
    assert solid.total_energy_j-before==pytest.approx(result['impulse_work_j'])
    assert np.allclose(solid.linear_momentum_n_s+solid.support_impulse_n_s,J,atol=1e-12)
    dt=solid.max_dt_s*.05
    e0=solid.total_energy_j
    solid.step(dt)
    assert solid.elapsed_s==dt
    assert np.linalg.norm(solid.displacement_m)>0
    assert np.any(np.abs(solid.stress_pa())>0)
    assert solid.elastic_energy_j>0
    assert abs(solid.total_energy_j-e0)<e0*.01
    assert np.array_equal(solid.displacement_m[solid.fixed_nodes],np.zeros((len(solid.fixed_nodes),3)))


def test_rejects_invalid_step_without_mutating_any_owner():
    solid=cube(fixed=True)
    snap=solid.to_dict()
    for dt in (np.nan,np.inf,-np.inf,0,-1,True,solid.max_dt_s*1.001):
        with pytest.raises(ValueError):solid.step(dt)
        assert solid.to_dict()==snap
    for f in (np.full_like(solid.mesh.xyz,np.nan),np.zeros((2,3))):
        with pytest.raises(ValueError):solid.step(solid.max_dt_s*.1,f)
        assert solid.to_dict()==snap
    with pytest.raises(ValueError):solid.apply_surface_impulse([10,20,30],[1,0,0])
    assert solid.to_dict()==snap


def test_large_strain_rejected_atomically_and_mesh_is_not_changed():
    solid=cube(fixed=True)
    solid.apply_surface_impulse([.1,.05,.05],[0,0,50.])
    snapshot=solid.to_dict()
    with pytest.raises(ValueError,match='small-strain'):
        solid.step(solid.max_dt_s*.1)
    assert solid.to_dict()==snapshot


def test_snapshot_restores_bit_identical_continuation_and_elastic_energy():
    solid=cube(fixed=True)
    solid.apply_surface_impulse([.1,.05,.05],[0,0,.0001])
    dt=solid.max_dt_s*.08
    for _ in range(8):solid.step(dt)
    stored=json.loads(json.dumps(solid.to_dict()))
    restored=DynamicTetSolid.from_dict(stored)
    assert restored.to_dict()==stored
    for _ in range(12):
        solid.step(dt)
        restored.step(dt)
    assert restored.to_dict()==solid.to_dict()
    assert restored.total_energy_j==solid.total_energy_j


def test_reference_mesh_revision_cannot_change_behind_solvers_back():
    solid=cube()
    solid.mesh.xyz[0,0]+=.001
    with pytest.raises(RuntimeError,match='reference mesh changed'):
        solid.step(1e-6)


def test_modal_solution_converges_to_independent_harmonic_reference():
    proto=cube(fixed=True)
    free=proto._free
    masses=proto._mass_dofs[free]
    eigenvalues, modes=eigh(proto._kff.toarray(),np.diag(masses))
    index=np.flatnonzero(eigenvalues>1)[0]
    omega=math.sqrt(eigenvalues[index])
    mode=modes[:,index]
    mode/=np.max(np.abs(mode))
    amplitude=2e-5
    duration=math.pi/(2*omega)
    errors=[]
    for factor in (.32,.16):
        solid=cube(fixed=True)
        dt_max=solid.max_dt_s*factor
        steps=math.ceil(duration/dt_max)
        dt=duration/steps
        initial=np.zeros(solid.velocity_m_s.size)
        initial[solid._free]=amplitude*omega*mode
        solid.set_initial_state(velocity_m_s=initial.reshape((-1,3)))
        initial=solid.total_energy_j
        for _ in range(steps):solid.step(dt)
        actual=solid.displacement_m.ravel()[solid._free]
        expected=amplitude*mode
        errors.append(float(np.linalg.norm(actual-expected)/np.linalg.norm(expected)))
        assert abs(solid.total_energy_j-initial) < initial*.05
    assert errors[1]<errors[0]
    assert errors[1]<.008


def test_loaded_case_records_external_work_and_signed_numerical_residual():
    solid=cube(fixed=True)
    force=np.zeros_like(solid.mesh.xyz)
    force[-1,2]=.01
    for _ in range(20):solid.step(solid.max_dt_s*.05,force)
    assert solid.external_force_work_j>0
    assert solid.total_energy_j==pytest.approx(solid.external_force_work_j+solid.numerical_energy_residual_j,abs=1e-10)
    assert math.isfinite(solid.numerical_energy_residual_j)


def test_corrupt_snapshots_rejected():
    solid=cube(fixed=True)
    source=solid.to_dict()
    for key,value in [('version',3),('elapsed_s',np.nan),('steps',-1),('geometry_revision',-1),('geometry_revision',True),('support_impulse_n_s',[np.inf,0,0]),('velocity_m_s',[[1,2,3]])]:
        item=copy.deepcopy(source)
        item[key]=value
        with pytest.raises((ValueError,TypeError)):
            DynamicTetSolid.from_dict(item)
