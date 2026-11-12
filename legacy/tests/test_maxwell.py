"""Periodic vacuum Maxwell curl dynamics, energy, divergence and CFL."""
import numpy as np
import pytest
from systema.e_electromagnetism.maxwell import PeriodicMaxwell3D, LIGHT_SPEED
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator


def wave():
    f=PeriodicMaxwell3D.vacuum((32,8,8),.5)
    x=np.arange(32)*f.dx
    e=np.sin(2*np.pi*x/(32*f.dx))[:,None,None]
    f.E[1]=e
    f.B[2]=e/LIGHT_SPEED
    return f


def test_vacuum_wave_transports_energy_and_preserves_divergence():
    f=wave()
    e0=f.energy_j
    initial=f.E.copy()
    dt=.4*f.dx/(np.sqrt(3)*LIGHT_SPEED)
    for _ in range(80): f.step(dt)
    assert np.max(np.abs(f.E-initial))>.1
    assert abs(f.energy_j/e0-1)<.001
    assert f.max_divergence_e<1e-12
    assert f.max_divergence_b<1e-19
    assert f.elapsed_s==pytest.approx(80*dt)


def test_unstable_full_world_timestep_rejected_without_mutation():
    f=wave()
    before=f.to_dict()
    with pytest.raises(RuntimeError,match='substeps'):
        f.step(.02)
    assert f.to_dict()==before


def test_snapshot_restarts_maxwell_evolution():
    f=wave()
    h=1e-10
    f.step(h)
    restored=PeriodicMaxwell3D.from_dict(f.to_dict())
    assert restored.to_dict()==f.to_dict()
    f.step(h);restored.step(h)
    assert np.array_equal(f.E,restored.E)
    assert np.array_equal(f.B,restored.B)


def test_coupled_world_maxwell_coordinator_and_transaction():
    sim=CoupledSimulator(World(3))
    sim.register_maxwell('vacuum',wave())
    before=sim.to_dict()
    candidate=sim.transactional_step(1e-10)
    assert sim.to_dict()==before
    assert candidate.world.time==pytest.approx(1e-10)
    assert candidate.maxwell_fields['vacuum'].steps==1
    restored=CoupledSimulator.from_dict(candidate.to_dict())
    assert restored.maxwell_fields['vacuum'].to_dict()==candidate.maxwell_fields['vacuum'].to_dict()


def test_maxwell_cfl_checks_before_other_owners_mutate():
    sim=CoupledSimulator(World())
    f=wave();sim.register_maxwell('wave',f)
    before=sim.to_dict()
    with pytest.raises(RuntimeError,match='substeps'):sim.step(.01)
    assert sim.to_dict()==before


def test_nonfinite_or_incompatible_fields_refused():
    with pytest.raises(ValueError):PeriodicMaxwell3D.vacuum((2,8,8),1.)
    f=wave()
    with pytest.raises(ValueError):f.curl(np.zeros((2,3,3,3)))
    bad=f.E.copy();bad[0,0,0,0]=float('nan')
    with pytest.raises(ValueError):PeriodicMaxwell3D(bad,f.B,.5)
