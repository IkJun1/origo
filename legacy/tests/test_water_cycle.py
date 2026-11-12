"""Closed local precipitation/evaporation/soil/plant water budget."""
import copy
import numpy as np
import pytest
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator


def create():
    w=World(3);w.enable_terrain(cell_m=12,amplitude_m=.2)
    sim=CoupledSimulator(w)
    sim.register_terrain_water((60,60),(5,4),2.,initial_depth_m=.01)
    sim.register_terrain_soil(depth_m=1,porosity=.5,saturation=.2,
                               infiltration_m_s=.00005)
    sim.register_hydrologic_cycle(rainfall_rate_m_s=.001,
                                  evaporation_rate_m_s=.0002,
                                  initial_atmospheric_water_m3=1.)
    sim.register_local_plants(8.)
    sim.add_local_plant('grass1','grass',(1,1),.3)
    return sim


def test_finite_reservoir_rain_evap_plant_transpiration_is_closed():
    sim=create()
    initial=sim.soil_water.total_water_m3(sim.water)
    carbon=sim.local_plants.total_carbon_kg
    for i in range(100):
        sim.step(.5)
        assert sim.soil_water.total_water_m3(sim.water)==pytest.approx(initial,abs=1e-11)
    assert sim.local_plants.total_carbon_kg==pytest.approx(carbon,abs=1e-12)
    assert sim.diagnostics.atmosphere_rain_m3>0
    assert sim.diagnostics.surface_evaporation_m3>0
    assert sim.diagnostics.soil_infiltrated_m3>0
    assert sim.soil_water.atmospheric_water_m3>=0


def test_rain_cannot_exceed_finite_atmospheric_inventory():
    sim=create()
    soil=sim.soil_water
    sim.hydrologic_cycle.rainfall_rate_m_s=1000.
    sim.hydrologic_cycle.evaporation_rate_m_s=0.
    original=soil.total_water_m3(sim.water)
    rain=sim.hydrologic_cycle.exchange(sim.water,soil,100.)
    assert rain['rain_m3']==pytest.approx(1.)
    assert soil.atmospheric_water_m3==0
    assert soil.total_water_m3(sim.water)==pytest.approx(original,abs=1e-12)


def test_surface_evaporation_is_cell_limited():
    sim=create();water=sim.water;soil=sim.soil_water
    soil.atmospheric_water_m3=0.
    sim.hydrologic_cycle.rainfall_rate_m_s=0.
    sim.hydrologic_cycle.evaporation_rate_m_s=100.
    initial=soil.total_water_m3(water)
    moved=sim.hydrologic_cycle.exchange(water,soil,10.)
    assert moved['evaporation_m3']==pytest.approx(.01*water.dx**2*water.depth.size)
    assert np.min(water.depth)>=0
    assert water.volume_m3==pytest.approx(0.)
    assert soil.total_water_m3(water)==pytest.approx(initial,abs=1e-12)


def test_cycle_roundtrip_deterministic_and_transactionally_safe():
    sim=create()
    for _ in range(5):sim.step(1.)
    restored=CoupledSimulator.from_dict(copy.deepcopy(sim.to_dict()))
    for _ in range(20):
        sim.step(.2);restored.step(.2)
    assert restored.to_dict()==sim.to_dict()
    source=sim.to_dict()
    candidate=sim.transactional_step(.01)
    assert sim.to_dict()==source
    assert candidate.hydrologic_cycle.total_rain_m3>sim.hydrologic_cycle.total_rain_m3


def test_invalid_registration_does_not_create_water_or_incomplete_cycle():
    w=World();sim=CoupledSimulator(w)
    with pytest.raises(RuntimeError):sim.register_hydrologic_cycle()
    w.enable_terrain()
    sim.register_terrain_water((0,0),(2,2),1.)
    sim.register_terrain_soil()
    original=sim.soil_water.total_water_m3(sim.water)
    with pytest.raises(ValueError):sim.register_hydrologic_cycle(initial_atmospheric_water_m3=-1)
    with pytest.raises(ValueError):sim.register_hydrologic_cycle(evaporation_rate_m_s=float('inf'))
    assert sim.hydrologic_cycle is None
    assert sim.soil_water.total_water_m3(sim.water)==original
