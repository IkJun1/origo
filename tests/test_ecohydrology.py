"""Closed-bookkeeping soil/vegetation tests, no field calibration claims."""
import numpy as np
import pytest
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.f_fluids.fluids import SurfaceWater
from systema.g_ecology.ecohydrology import SoilWaterGrid,IndividualPlant,PlantPopulation


def make_system():
    w=World(31)
    w.enable_terrain(cell_m=12,amplitude_m=1.)
    sim=CoupledSimulator(w)
    sim.register_terrain_water((60.,65.),(8,6),2.,initial_depth_m=.1)
    sim.register_terrain_soil(depth_m=.8,porosity=.4,saturation=.1,
                              infiltration_m_s=0.002)
    sim.register_local_plants(5.)
    sim.add_local_plant('plant-1','grass',(3,2),.2)
    sim.add_local_plant('plant-2','tree',(4,2),.5)
    return sim


def test_soil_infiltration_moves_exact_volume_between_owners():
    s=SurfaceWater.flat(4,4,dx=2.)
    s.depth[:]=.1
    soil=SoilWaterGrid.uniform((4,4),2.,depth_m=1.,porosity=.3,
                                saturation=.25,infiltration_m_s=.01)
    before=soil.total_water_m3(s)
    moved=soil.infiltrate(s,2.)
    assert moved>0
    assert soil.total_water_m3(s)==pytest.approx(before,abs=1e-12)
    assert s.depth.min()>=0
    assert soil.capacity_fraction.max()<=1.


def test_soil_grid_incompatible_preflight_preserves_both_owners():
    s=SurfaceWater.flat(4,4,dx=2.)
    soil=SoilWaterGrid.uniform((2,2),2.)
    original_s=s.depth.copy()
    original_soil=soil.water_m3.copy()
    with pytest.raises(ValueError):soil.infiltrate(s,2.)
    assert np.array_equal(s.depth,original_s)
    assert np.array_equal(soil.water_m3,original_soil)


def test_plants_and_surface_soil_atmosphere_conserve_water_and_carbon():
    sim=make_system()
    water=sim.water
    soil=sim.soil_water
    plants=sim.local_plants
    before_c=plants.total_carbon_kg
    before_w=soil.total_water_m3(water)
    for _ in range(100):sim.step(10.)
    assert plants.total_carbon_kg==pytest.approx(before_c,abs=1e-11)
    assert soil.total_water_m3(water)==pytest.approx(before_w,abs=1e-10)
    assert plants.carbon_assimilation_kg>0
    assert plants.water_transpired_m3>0
    assert sim.diagnostics.soil_infiltrated_m3>0
    assert sim.diagnostics.plant_water_transpired_m3==pytest.approx(plants.water_transpired_m3)
    assert np.all(soil.water_m3>=0)
    assert np.all(soil.water_m3<=soil.capacity_m3+1e-12)


def test_plant_geometry_anchored_to_same_terrain_as_water():
    sim=make_system()
    p=sim.local_plants.plants['plant-1']
    assert p.position_m[0]==pytest.approx(67.)
    assert p.position_m[1]==pytest.approx(70.)
    assert p.position_m[2]==pytest.approx(sim.world.terrain.height(67.,70.))


def test_individual_carbon_ownership_rejects_duplicate_without_debit():
    sim=make_system()
    before=sim.local_plants.total_carbon_kg
    atmospheric=sim.local_plants.atmospheric_carbon_kg
    with pytest.raises(ValueError,match='duplicate'):
        sim.add_local_plant('plant-1','grass',(3,2),.1)
    with pytest.raises(ValueError,match='outside soil'):
        sim.add_local_plant('far','grass',(30,2),.1)
    with pytest.raises(ValueError,match='insufficient atmospheric'):
        sim.add_local_plant('huge','tree',(3,2),1000.)
    assert sim.local_plants.total_carbon_kg==before
    assert sim.local_plants.atmospheric_carbon_kg==atmospheric


def test_plant_invalid_environment_rejected_before_state_mutation():
    sim=make_system();plants=sim.local_plants;soil=sim.soil_water
    before=(plants.to_dict(),soil.water_m3.copy())
    with pytest.raises(ValueError,match='finite environmental'):
        plants.step(soil,10.,ambient_k=float('nan'))
    assert plants.to_dict()==before[0]
    assert np.array_equal(soil.water_m3,before[1])


def test_snapshot_replay_is_bitwise_deterministic_for_local_ecosystem():
    sim=make_system()
    for _ in range(12):sim.step(5.)
    restored=CoupledSimulator.from_dict(sim.to_dict())
    assert restored.local_plants.to_dict()==sim.local_plants.to_dict()
    assert np.array_equal(restored.soil_water.water_m3,sim.soil_water.water_m3)
    for _ in range(20):
        sim.step(5.)
        restored.step(5.)
    assert restored.local_plants.to_dict()==sim.local_plants.to_dict()
    assert np.array_equal(restored.soil_water.water_m3,sim.soil_water.water_m3)
    assert np.array_equal(restored.water.depth,sim.water.depth)


def test_old_coupled_snapshot_works_without_new_owners():
    w=World()
    old=CoupledSimulator(w).to_dict()
    old['version']=10
    del old['soil_water']
    del old['local_plants']
    restored=CoupledSimulator.from_dict(old)
    assert restored.soil_water is None
    assert restored.local_plants is None


def test_soil_and_plants_are_opt_in_and_require_integration_order():
    sim=CoupledSimulator(World())
    with pytest.raises(RuntimeError):sim.register_terrain_soil()
    with pytest.raises(RuntimeError):sim.register_local_plants()
    sim.world.enable_terrain()
    sim.register_terrain_water((0,0),(4,4),1.)
    with pytest.raises(ValueError):sim.register_terrain_soil(porosity=0.)
    assert sim.soil_water is None
    sim.register_terrain_soil()
    sim.register_local_plants()
    with pytest.raises(ValueError):sim.register_local_plants()
