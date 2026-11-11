"""Body-anchored rule animal motion, finite energy, collision, and replay."""
import numpy as np
import pytest
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.k_mechanics.mechanics import Body,Contact
from systema.g_ecology.animal_physics import PhysicalAnimalState


def make_sim():
    world=World(14)
    world.enable_terrain(amplitude_m=.3)
    sim=CoupledSimulator(world)
    sim.register_physical_animal('deer-1',species='deer',position=(65,65),
                                 stored_energy_j=200000.)
    return sim


def test_body_anchored_animal_uses_forces_and_does_not_teleport():
    sim=make_sim()
    state=sim.physical_animals['deer-1']
    b=sim.world.mechanics.bodies[state.body_id]
    first=b.position.copy()
    sim.set_physical_animal_goal('deer-1',(first[0]+5.,first[1]))
    assert np.array_equal(b.position,first)
    for _ in range(150):sim.step(.02)
    assert b.position[0]>first[0]+.1
    assert np.allclose(sim.world.animals['deer-1'].position,b.position)
    assert state.organism.stored_energy_j<200000.
    assert state.total_traction_work_j>0
    assert sim.world.animals['deer-1'].action=='seek'


def test_animal_cannot_teleport_or_walk_when_airborne():
    sim=make_sim()
    b=sim.world.mechanics.bodies['animal:deer-1']
    sim.set_physical_animal_goal('deer-1',(70,65))
    b.position[2]+=10.
    before=b.position.copy()
    sim._animal_force_step(.01)
    assert np.allclose(b.force,0.)
    assert sim.world.animals['deer-1'].action=='airborne'
    assert np.array_equal(b.position,before)


def test_impact_updates_reduced_tissue_and_blood_state():
    sim=make_sim()
    state=sim.physical_animals['deer-1']
    b=sim.world.mechanics.bodies[state.body_id]
    before=state.organism.blood_kg
    contact=Contact(state.body_id,None,4500.,b.position.copy(),
                    np.array([0.,0.,1.]),9.)
    sim._animal_state_step(.02,[contact])
    assert state.organism.blood_kg<before
    assert sim.world.animals['deer-1'].health<1.
    assert sim.world.animals['deer-1'].position.tolist()==b.position.tolist()


def test_animal_snapshot_and_candidate_replay_match():
    sim=make_sim()
    sim.world.use_native_mechanics('cpu')  # CPU baseline: exact checkpoint replay (Chrono restarts within K2-rereg/K3-fea limits)
    sim.set_physical_animal_goal('deer-1',(72,65))
    for _ in range(10):sim.step(.02)
    restored=CoupledSimulator.from_dict(sim.to_dict())
    assert restored.to_dict()==sim.to_dict()
    for _ in range(10):
        sim.step(.02);restored.step(.02)
    assert restored.to_dict()==sim.to_dict()
    old=sim.to_dict()
    candidate=sim.transactional_step(.02)
    assert candidate.world.time>sim.world.time
    assert sim.to_dict()==old


def test_reject_duplicate_invalid_target_and_native_midstep():
    sim=make_sim()
    with pytest.raises(ValueError,match='duplicate'):
        sim.register_physical_animal('deer-1')
    with pytest.raises(ValueError):sim.set_physical_animal_goal('deer-1',(float('nan'),2))
    with pytest.raises(ValueError):sim.set_physical_animal_goal('deer-1',(9999.,2))
    # Chrono now integrates the same traction loads (tests/test_k02_chrono_animals.py).
