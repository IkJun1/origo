"""A single scene exercises the actual connected 3D world and carbon owners."""
import importlib.util
from pathlib import Path
from systema.connections.coupling import CoupledSimulator


def get_benchmark():
    path=Path(__file__).resolve().parents[1]/'scripts'/'benchmark_living_world.py'
    spec=importlib.util.spec_from_file_location('living_world_benchmark',path)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_living_world_benchmark_conserves_water_carbon_and_geometry_mass():
    r=get_benchmark().run(steps=35,dt=.02)
    assert r['passed']
    assert r['deterministic_restart']
    assert r['water_error_m3']<1e-9
    assert r['carbon_error_kg']<1e-10
    assert r['body_to_biomass_mass_error_kg']<1e-10
    assert r['plant_carbon_grazed_kg']>0
    assert r['soil_diffusion_substeps']>0


def test_living_world_has_no_second_hidden_biomass_inventory():
    sim=get_benchmark().make_world()
    stock=sim.local_plants.plants['grain'].carbon_kg
    body=sim.world.mechanics.bodies['plant:grain']
    from systema.g_ecology.plant_colliders import DRY_BIOMASS_CARBON_FRACTION
    assert body.mass*DRY_BIOMASS_CARBON_FRACTION==stock
    # If we counted this static collider as a second independent biological
    # inventory, world carbon would double count the same one individual.
    assert sim.local_plants.total_carbon_kg==15.
