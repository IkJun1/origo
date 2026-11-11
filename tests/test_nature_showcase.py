"""Denser 3D nature scene has real finite carbon and physical object owners."""
import pytest
from systema.i_integration.demos.nature_showcase import PLANTS,create_nature_showcase
from systema.i_integration.prototype import create_living_prototype
from systema.i_integration.observer_scene import observer_scene
from systema.connections.transaction import closed_budgets

def test_nature_showcase_contains_authoritative_individuals_and_materials():
    sim=create_nature_showcase(31)
    frame=observer_scene(sim)
    assert len(frame['plants'])==len(PLANTS)+2
    assert len(frame['animals'])==2
    assert len(frame['bodies'])>=20
    assert len(sim.plant_colliders)==len(frame['plants'])
    assert all('plant:'+p['id'] in sim.world.geometry for p in frame['plants'])
    assert 'fallen_log_west' in sim.world.geometry
    assert frame['water']['volume_m3']>0

def test_nature_ecology_conserves_water_and_carbon():
    sim=create_nature_showcase(19)
    before=sim.to_dict()
    budgets=closed_budgets(sim)
    after=sim.transactional_step(.02)
    assert sim.to_dict()==before
    assert closed_budgets(after)==pytest.approx(budgets,rel=1e-10,abs=1e-9)
    assert after.world.time==pytest.approx(.02)

def test_smaller_research_reference_remains_unchanged():
    small=create_living_prototype(27)
    large=create_nature_showcase(27)
    assert len(small.local_plants.plants)==2
    assert len(small.physical_animals)==1
    assert len(large.local_plants.plants)>2
    assert len(large.physical_animals)==2

def test_nature_world_seed_reproduces_all_world_owners():
    assert create_nature_showcase(27).to_dict()==create_nature_showcase(27).to_dict()
