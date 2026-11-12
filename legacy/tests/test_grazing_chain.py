"""Finite plant->animal dietary carbon->atmosphere food-chain budget."""
import copy
import pytest
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.g_ecology.animal_physics import DIET_ENERGY_J_PER_KG_C


def make():
    world=World(42);world.enable_terrain(amplitude_m=.2)
    sim=CoupledSimulator(world)
    sim.register_terrain_water((60,60),(8,8),2.,initial_depth_m=.05)
    sim.register_terrain_soil()
    sim.register_local_plants(20.)
    sim.add_local_plant('grass','grass',(2,2),2.)
    sim.register_physical_animal('deer',species='deer',position=(65.,65.),
                                 stored_energy_j=10000.)
    sim.register_grazing_link('deer','grass',carbon_rate_kg_s=.01,reach_m=3.)
    return sim


def test_grazing_transfers_named_carbon_and_energy_without_inventing_mass():
    sim=make()
    initial=sim.local_plants.total_carbon_kg
    plant_mass=sim.local_plants.plants['grass'].carbon_kg
    first_energy=sim.physical_animals['deer'].organism.stored_energy_j
    sim.step(.2)
    assert sim.local_plants.total_carbon_kg==pytest.approx(initial,abs=1e-12)
    assert sim.local_plants.plants['grass'].carbon_kg<plant_mass
    assert sim.local_plants.animal_dietary_carbon_kg['deer']>0
    assert sim.diagnostics.dietary_carbon_grazed_kg>0
    assert sim.physical_animals['deer'].organism.stored_energy_j>first_energy
    assert sim.world.animals['deer'].action=='graze'


def test_animal_dietary_carbon_respiration_returns_to_atmosphere():
    sim=make()
    sim.step(.2)
    first_atmosphere=sim.local_plants.atmospheric_carbon_kg
    first_diet=sim.local_plants.animal_dietary_carbon_kg['deer']
    sim.grazing_links.clear()
    before=sim.local_plants.total_carbon_kg
    for _ in range(10):sim.step(.2)
    assert sim.local_plants.atmospheric_carbon_kg>first_atmosphere
    assert sim.local_plants.animal_dietary_carbon_kg['deer']<first_diet
    assert sim.local_plants.total_carbon_kg==pytest.approx(before,abs=1e-12)
    assert sim.diagnostics.dietary_carbon_respired_kg>0


def test_plant_food_depletion_donor_limited_and_finite_energy():
    sim=make()
    sim.local_plants.plants['grass'].carbon_kg=.0002
    sim.grazing_links[0]=sim.grazing_links[0].__class__('deer','grass',10.,3.)
    original=sim.local_plants.total_carbon_kg
    sim.step(.1)
    assert sim.local_plants.plants['grass'].carbon_kg>=0
    assert sim.local_plants.animal_dietary_carbon_kg['deer']<=.0002+1e-9  # bounded new photosynthesis can add a few picograms
    assert sim.local_plants.total_carbon_kg==pytest.approx(original,abs=1e-12)


def test_food_chain_snapshot_and_candidate_step_stable():
    sim=make()
    sim.step(.02)
    snap=copy.deepcopy(sim.to_dict())
    restored=CoupledSimulator.from_dict(snap)
    assert restored.to_dict()==snap
    before=sim.local_plants.total_carbon_kg
    candidate=sim.transactional_step(.02)
    assert candidate.local_plants.total_carbon_kg==pytest.approx(before,abs=1e-12)
    assert sim.to_dict()==snap


def test_invalid_link_and_snapshot_identity_rejected_preflight():
    sim=make()
    with pytest.raises(ValueError):sim.register_grazing_link('deer','grass')
    with pytest.raises(ValueError):sim.register_grazing_link('wolf','grass')
    with pytest.raises(ValueError):sim.register_grazing_link('deer','missing')
    with pytest.raises(ValueError):sim.register_grazing_link('deer','grass',carbon_rate_kg_s=-1)
    data=sim.to_dict()
    data['grazing_links'][0]['animal_id']='missing'
    with pytest.raises(ValueError,match='snapshot grazing'):CoupledSimulator.from_dict(data)
