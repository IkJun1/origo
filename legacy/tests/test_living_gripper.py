"""External agent body-to-stone manipulation in one running 3D living world."""
import pytest
from systema.i_integration.demos.living_gripper_demo import make_living_gripper_world,run_living_gripper
from systema.i_integration.gripper import closest_graspable_surface
from systema.connections.transaction import closed_budgets
from systema.connections.coupling import CoupledSimulator


def test_actor_starts_with_very_near_real_rock_contact_not_target_id():
    sim=make_living_gripper_world(29)
    assert 'stone' in sim.world.mechanics.bodies
    assert len(sim.local_plants.plants)==2
    assert len(sim.physical_animals)==1
    contact=closest_graspable_surface(sim.world,'actor_body')
    assert contact is not None
    assert contact[1]=='stone'
    assert contact[0]==pytest.approx(.001,abs=1e-8)


def test_ecological_world_gripper_moves_rock_and_preserves_all_known_budgets(tmp_path):
    record=run_living_gripper(tmp_path/'grasp.json',seed=29,steps=10,dt=.015)
    assert record['passed']
    assert record['final_grasp_count']==1
    assert record['carried_stone_displacement_m'][1]>1e-5
    assert record['water_balance_error_m3']==pytest.approx(0,abs=1e-9)
    assert record['carbon_balance_error_kg']==pytest.approx(0,abs=1e-10)
    assert record['animal_count']==1
    assert record['living_plant_count']==2
    sim=CoupledSimulator.load(tmp_path/'grasp.checkpoint.json')
    assert len(sim.world.mechanics.grasps)==1
    assert 'stone' in sim.world.mechanics.bodies


def test_original_living_world_is_unchanged_by_optional_gripper_setup():
    from systema.i_integration.prototype import create_living_prototype
    original=create_living_prototype(9)
    augmented=make_living_gripper_world(9)
    assert original.world.mechanics.bodies.keys()<=augmented.world.mechanics.bodies.keys()
    assert 'actor_body' not in original.world.mechanics.bodies
    assert closed_budgets(original)==closed_budgets(augmented)


def test_bad_parameters_refused_without_creating_output(tmp_path):
    with pytest.raises(ValueError):
        run_living_gripper(tmp_path/'bad.json',steps=0)
    assert not list(tmp_path.iterdir())
