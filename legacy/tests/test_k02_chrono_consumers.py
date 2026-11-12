"""K02: contact consumers run on Chrono contact records (progress checklist, criteria fixed before the run)."""
import numpy as np
import pytest

pytest.importorskip('pychrono')

from systema.connections.coupling import CoupledSimulator
from systema.s_solids.fem import TetModel
from systema.m_matter.geometry import VoxelSolid
from systema.k_mechanics.mechanics import Body
from systema.k_mechanics.voxel_contacts import rotation_matrix
from systema.w_world.world import World


def drop(body, solid=None):
    w = World(3)
    w.mechanics.ground_z = 0.
    w.mechanics.ground_material = 'granite'
    w.add_body(body, solid)
    w.use_native_mechanics('chrono')
    return CoupledSimulator(w)


def test_drop_sounds_and_heats_from_chrono_records():
    sim = drop(Body('ball', (64., 64., .6), radius=.1, mass=1., material='iron'))
    sim.register_thermal('ball', area=0.)
    sim.register_contact_heat('ball', .5)
    heat0 = sim.thermal['ball'].energy_j
    booked = 0.
    for _ in range(400):
        sounds = len(sim.world.acoustics.events)
        sim.step(1e-3, mechanics_substeps=1)
        records = sim.world.mechanics.last_contacts
        loud = sum(c.impulse > .02 and abs(c.relative_speed) > .5 for c in records)
        assert len(sim.world.acoustics.events) - sounds == loud
        booked += sum(c.dissipated_energy_j for c in records)
    assert len(sim.world.acoustics.events) >= 1
    heat = sim.thermal['ball'].energy_j - heat0
    assert booked > 1.
    assert heat == pytest.approx(.5*booked, abs=1e-9)
    assert sim.world.mechanics.contact_thermalized_j == pytest.approx(heat, abs=1e-9)


def test_voxel_impact_wears_the_thrown_block():
    # Scene fixed after the first run: a granite block dropped 0.5 m on granite wears nothing on the CPU
    # either (one 1.25e-4 m^3 cell costs ~6e4 J), so the criterion could not discriminate.
    sim = drop(Body('block', (64., 64., .05), velocity=(0., 0., -30.), material='clay'),
               VoxelSolid.block((.02,)*3, .002, 'clay'))
    for _ in range(20):
        sim.step(1e-3, mechanics_substeps=1)
    assert sim.diagnostics.eroded_mass_kg > 0.


def test_structure_window_carries_the_recorded_impact():
    world = World(104)
    world.mechanics.gravity[:] = 0.
    world.mechanics.ground_z = -100.
    beam = world.add_body(Body('beam', (64., 64., 3.), static=True, material='iron'),
                          solid=VoxelSolid.block((1., .2, .2), .1, 'iron'))
    tool = world.add_body(Body('tool', beam.position + np.array([.4, 0., .151]), velocity=(.8, 0., -1.),
                               radius=.05, mass=1., material='iron'))
    world.use_native_mechanics('chrono')
    sim = CoupledSimulator(world)
    model = TetModel.cube(10, 2, 2, .1)
    model.xyz -= np.array([.5, .1, .1])
    fixed = np.flatnonzero(np.isclose(model.xyz[:, 0], -.5))
    momentum = tool.mass*tool.velocity.copy()
    sim.step(.01, mechanics_substeps=1)
    report = sim.contact_structure_response('beam', model, fixed, 1e9, .2)
    expected = rotation_matrix(beam.orientation).T@(momentum - tool.mass*tool.velocity)/.01
    loads = np.asarray(report['nodal_forces_local_n']).sum(axis=0)
    assert report['contact_count'] >= 1 and expected[2] < 0.
    assert np.allclose(loads, expected, rtol=1e-9, atol=0.)
    assert report['force_balance_residual_n'] < 1e-8
    assert report['moment_balance_residual_n_m'] < 1e-8
