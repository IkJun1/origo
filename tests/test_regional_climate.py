"""Deterministic seasonal weather is connected to finite local owners."""
import copy
import pytest
from systema.w_world.world import World,DAY,Region
from systema.connections.coupling import CoupledSimulator
from systema.g_ecology.climate_boundary import RegionalClimateBoundary


def build(seed=23):
    w=World(seed);w.enable_terrain(amplitude_m=.4)
    sim=CoupledSimulator(w)
    sim.register_terrain_water((60,60),(6,6),2.,initial_depth_m=.08)
    sim.register_terrain_soil()
    sim.register_hydrologic_cycle(initial_atmospheric_water_m3=1.,
                                  evaporation_rate_m_s=2e-9)
    sim.register_local_plants(8.)
    sim.add_local_plant('grain','grain',(2,2),1.)
    sim.bind_regional_climate(0,0)
    return sim


def test_weather_forcing_is_the_same_region_day_function_for_all_owners():
    sim=build()
    driver=sim.regional_climate
    weather=Region(0,0,sim.world.seed).weather(0)
    carbon_before=sim.local_plants.total_carbon_kg
    water_before=sim.soil_water.total_water_m3(sim.water)
    sim.step(.01)
    assert sim.ambient_k==pytest.approx(weather[0])
    assert sim.local_insolation==pytest.approx(weather[2])
    assert sim.hydrologic_cycle.rainfall_rate_m_s==pytest.approx(weather[1]/DAY)
    assert sim.local_plants.total_carbon_kg==pytest.approx(carbon_before,abs=1e-12)
    assert sim.soil_water.total_water_m3(sim.water)==pytest.approx(water_before,abs=1e-12)


def test_climate_changes_with_day_without_changing_seed_or_regions():
    sim=build(71)
    first=sim.regional_climate.sample(sim.world.seed,0.)
    later=sim.regional_climate.sample(sim.world.seed,DAY*120.)
    assert (later['ambient_k']!=first['ambient_k']
            or later['insolation']!=first['insolation'])
    assert sim.world.regions=={}  # weather query has no lazy-region side effects
    assert first==RegionalClimateBoundary(0,0).sample(sim.world.seed,0.)


def test_regional_climate_restart_and_candidate_transaction():
    sim=build()
    sim.step(.01)
    snap=copy.deepcopy(sim.to_dict())
    restored=CoupledSimulator.from_dict(snap)
    assert restored.to_dict()==snap
    candidate=sim.transactional_step(.01)
    assert sim.to_dict()==snap
    assert candidate.regional_climate==sim.regional_climate
    assert candidate.soil_water.total_water_m3(candidate.water)==pytest.approx(
        sim.soil_water.total_water_m3(sim.water),abs=1e-11)


def test_no_unbounded_rainfall_from_regional_climate_even_at_huge_precip_scale():
    sim=build()
    sim.regional_climate=RegionalClimateBoundary(0,0,rainfall_scale=4.)
    initial=sim.soil_water.total_water_m3(sim.water)
    for _ in range(20):sim.step(.05)
    assert sim.soil_water.total_water_m3(sim.water)==pytest.approx(initial,abs=1e-11)
    assert sim.soil_water.atmospheric_water_m3>=0.


def test_invalid_climate_binding_leaves_owners_untouched():
    sim=build()
    before=sim.to_dict()
    unbound=build()
    unbound.regional_climate=None
    with pytest.raises(ValueError,match='region'):
        unbound.bind_regional_climate(64,0)
    # Existing registration is rejected before a conflicting new climate
    # profile can overwrite the committed forcing.
    with pytest.raises(ValueError,match='already bound'):
        sim.bind_regional_climate(0,0)
    assert sim.to_dict()==before
    with pytest.raises(ValueError):RegionalClimateBoundary(0,0,temperature_offset_k=float('nan'))
    with pytest.raises(ValueError):RegionalClimateBoundary(0,0,insolation_scale=-.1)


def test_new_climate_requires_finite_rain_and_plant_owners():
    w=World()
    sim=CoupledSimulator(w)
    with pytest.raises(RuntimeError):sim.bind_regional_climate(0,0)
