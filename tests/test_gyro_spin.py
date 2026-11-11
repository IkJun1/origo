"""Free asymmetric rigid solids obey Euler gyroscope equation in world frame."""
# CPU baseline file: CPU rigid integrator exactness; Chrono counterparts are the tests/test_k0*_chrono_*.py files.
import numpy as np
import pytest
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.m_matter.geometry import VoxelSolid
from systema.connections.coupling import CoupledSimulator


def free_asymmetric():
    w=World(103,mechanics='cpu')
    w.mechanics.gravity[:]=0
    w.mechanics.ground_z=-100
    shape=VoxelSolid.block((.5,.3,.2),.1,'wood')
    b=w.add_body(Body('spinning',(64,64,10.),material='wood'),shape)
    b.angular_velocity[:]=[2.,3.,6.]
    return w,b


def invariants(w):
    b=w.mechanics.bodies['spinning']
    return w.mechanics.angular_momentum().copy(),w.mechanics.kinetic_energy()


def test_rotating_nonuniform_inertia_needs_gyroscopic_term_for_L_conservation():
    w,b=free_asymmetric()
    eig=np.linalg.eigvalsh(b.inertia_local)
    assert eig[-1]>eig[0]*1.5
    initial_l,initial_energy=invariants(w)
    for _ in range(1200):
        w.step_mechanics(.0002,substeps=1)
    result_l,final_energy=invariants(w)
    assert np.linalg.norm(result_l-initial_l)/np.linalg.norm(initial_l)<.002
    assert abs(final_energy-initial_energy)/initial_energy<.002
    assert not np.allclose(b.angular_velocity,[2,3,6],atol=.05)


def test_free_torque_rotation_is_reproducible_across_checkpoint_restart():
    w,b=free_asymmetric()
    sim=CoupledSimulator(w)
    for _ in range(100): sim.step(.0005,mechanics_substeps=1)
    snapshot=sim.to_dict()
    twin=CoupledSimulator.from_dict(snapshot)
    assert twin.to_dict()==snapshot
    for _ in range(100):
        sim.step(.0005,mechanics_substeps=1)
        twin.step(.0005,mechanics_substeps=1)
    assert twin.to_dict()==sim.to_dict()


def test_spherical_body_retains_constant_world_spin_without_torque():
    w=World(11,mechanics='cpu');w.mechanics.gravity[:]=0;w.mechanics.ground_z=-100
    b=w.add_body(Body('sphere',(64,64,10.),mass=2.,radius=.2))
    b.angular_velocity[:]=[1.2,2.3,3.4]
    before=b.angular_velocity.copy()
    for _ in range(100):w.step_mechanics(.001)
    assert b.angular_velocity==pytest.approx(before,abs=1e-12)


def test_zero_spin_and_zero_torque_stay_exactly_zero_on_asymmetric_shape():
    w,b=free_asymmetric()
    b.angular_velocity[:]=0.
    for _ in range(40):w.step_mechanics(.01,substeps=2)
    assert np.array_equal(b.angular_velocity,np.zeros(3))
