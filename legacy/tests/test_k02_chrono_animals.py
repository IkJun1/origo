"""K02: physical animals walk and take impact damage on Chrono (progress checklist, criteria fixed before the run)."""
import numpy as np
import pytest

pytest.importorskip('pychrono')

from systema.connections.coupling import CoupledSimulator
from systema.k_mechanics.mechanics import Body
from systema.w_world.world import World


def deer():
    world = World(14)
    world.enable_terrain(amplitude_m=.3)
    sim = CoupledSimulator(world)
    state = sim.register_physical_animal('deer-1', species='deer', position=(65, 65), stored_energy_j=200000.)
    return sim, state, world.mechanics.bodies[state.body_id]


def test_deer_walks_to_its_goal_by_traction_on_chrono():
    sim, state, body = deer()
    sim.world.use_native_mechanics('chrono')
    goal = body.position[:2] + np.array([5., 0.])
    sim.set_physical_animal_goal('deer-1', goal)
    for _ in range(500):
        sim.step(.02)
    assert np.linalg.norm(body.position[:2] - goal) <= 1.
    assert np.array_equal(sim.world.animals['deer-1'].position, body.position)
    assert state.total_traction_work_j > 0.


def test_thrown_rock_injures_the_deer_through_chrono_contact_records():
    sim, state, body = deer()
    sim.world.add_body(Body('rock', body.position + np.array([-1., 0., 0.]), velocity=(30., 0., 0.),
                            radius=.06, mass=5., material='iron'))
    sim.world.use_native_mechanics('chrono')
    blood = state.organism.blood_kg
    for _ in range(25):
        sim.step(.004)
    assert state.organism.blood_kg < blood
    assert sim.world.animals['deer-1'].health < 1.
