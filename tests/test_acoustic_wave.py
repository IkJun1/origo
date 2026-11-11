"""3D reflective acoustic finite volume, energy, CFL, snapshots and coupling."""
import numpy as np
import pytest
from systema.a_acoustics.acoustic_wave import AcousticWaveField3D
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator


def pulse():
    f=AcousticWaveField3D.still((16,16,16),.5)
    f.add_pressure_pulse((8,8,8),2.)
    return f


def test_reflective_wave_propagates_and_energy_is_stable():
    f=pulse()
    original=f.p.copy()
    energy=f.energy_j
    dt=.15*f.dx/(np.sqrt(3)*f.speed)
    for _ in range(120):f.step(dt)
    assert np.max(abs(f.p-original))>.1
    assert abs(f.energy_j/energy-1)<.012
    assert not np.any(f.ux[0]) and not np.any(f.ux[-1])
    assert not np.any(f.uy[:,0]) and not np.any(f.uy[:,-1])
    assert not np.any(f.uz[:,:,0]) and not np.any(f.uz[:,:,-1])


def test_acoustic_snapshot_and_restart_are_deterministic():
    f=pulse()
    f.step(1e-5)
    g=AcousticWaveField3D.from_dict(f.to_dict())
    assert f.to_dict()==g.to_dict()
    f.step(1e-5);g.step(1e-5)
    assert np.array_equal(f.p,g.p)
    assert np.array_equal(f.ux,g.ux)


def test_acoustic_subcycling_preflight_refuses_large_time_steps():
    sim=CoupledSimulator(World())
    sim.register_acoustic_wavefield('air',pulse())
    before=sim.to_dict()
    with pytest.raises(RuntimeError,match='substeps'):
        sim.step(100.)
    assert sim.to_dict()==before


def test_coupled_acoustic_energy_and_copy_on_write():
    sim=CoupledSimulator(World())
    sim.register_acoustic_wavefield('air',pulse())
    before=sim.to_dict()
    candidate=sim.transactional_step(2e-5)
    assert sim.to_dict()==before
    assert candidate.acoustic_wavefields['air'].steps==1
    assert candidate.world.time==pytest.approx(2e-5)
    assert candidate.acoustic_wavefields['air'].energy_j>0


def test_invalid_acoustic_boundaries_and_source_fail_closed():
    f=pulse()
    with pytest.raises(ValueError):f.add_pressure_pulse((20,2,2),1.)
    before=f.to_dict()
    with pytest.raises(ValueError):f.add_pressure_pulse((1,1,1),float('nan'))
    assert f.to_dict()==before
    v=f.ux.copy();v[0,0,0]=1.
    with pytest.raises(ValueError):
        AcousticWaveField3D(f.p,f.dx,velocity_x=v,velocity_y=f.uy,velocity_z=f.uz)
