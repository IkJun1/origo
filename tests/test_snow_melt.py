"""Finite precipitation, snow accumulation and liquid runoff share World land."""
import copy
import numpy as np
import pytest
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.connections.transaction import closed_budgets
from systema.o_optics.optics import Camera


def winter():
    w=World(44);w.enable_terrain(cell_m=14.,amplitude_m=.2)
    sim=CoupledSimulator(w)
    sim.register_terrain_water((60.,60.),(6,6),2.,initial_depth_m=.01)
    sim.register_terrain_soil(infiltration_m_s=0.)
    sim.register_hydrologic_cycle(rainfall_rate_m_s=.002,
                                  evaporation_rate_m_s=0.,
                                  initial_atmospheric_water_m3=2.)
    sim.register_local_plants(6.)
    sim.add_local_plant('pine','tree',(2,2),.5)
    sim.bind_plant_collider('pine')
    snow=sim.register_snowpack(snow_density_kg_m3=300.,
                               melt_rate_m_s_k=.001)
    return sim,snow


def test_freezing_precipitation_accumulates_real_height_and_snow_surface():
    sim,snow=winter()
    sim.ambient_k=263.15
    initial=closed_budgets(sim)['water_m3']
    old=sim.world.terrain.height(65.,65.)
    sim.step(.5)
    assert snow.total_water_m3>0
    assert snow.total_snowfall_m3>0
    assert sim.diagnostics.snow_accumulated_m3>0
    assert sim.world.terrain.height(65.,65.)>old
    assert sim.world.terrain.sample(65.,65.).material=='snow'
    assert closed_budgets(sim)['water_m3']==pytest.approx(initial,abs=1e-12)
    assert sim.soil_water.total_water_m3(sim.water)<initial  # excludes snow intentionally
    assert np.allclose(sim.water.terrain,sim.world.terrain.grid(
        sim.water_origin_xy,sim.water.depth.shape,sim.water.dx))


def test_warm_thaw_moves_all_snow_water_to_surface_without_creation():
    sim,snow=winter()
    sim.ambient_k=263.15
    sim.step(.5)
    stock=snow.total_water_m3
    start=closed_budgets(sim)['water_m3']
    sim.ambient_k=285.
    sim.hydrologic_cycle.rainfall_rate_m_s=0.
    sim.step(2.)
    assert snow.total_water_m3<stock
    assert snow.total_melt_m3>0
    assert sim.diagnostics.snow_melted_m3>0
    assert closed_budgets(sim)['water_m3']==pytest.approx(start,abs=1e-12)


def test_snow_shares_plant_root_and_collider_height_after_accumulation():
    sim,snow=winter()
    sim.ambient_k=260.
    plant=sim.local_plants.plants['pine']
    sim.step(.5)
    x,y,z=plant.position_m
    assert z==pytest.approx(sim.world.terrain.height(x,y))
    assert sim.world.mechanics.bodies['plant:pine'].position[2]+sim.world.geometry[
        'plant:pine'].origin[2]==pytest.approx(z)
    assert sim.world.surface_at(x,y).material=='snow'


def test_snow_and_sediment_can_coexist_in_the_same_terrain():
    sim,snow=winter()
    sim.register_terrain_sediment(initial_bed_depth_m=.08,erosion_rate_m_s=0.)
    sim.ambient_k=265.
    before=closed_budgets(sim)
    sim.step(.2)
    after=closed_budgets(sim)
    assert before.keys()==after.keys()
    for key in before: assert after[key]==pytest.approx(before[key],abs=1e-10)
    assert sim.world.terrain.sediment_layer is not None
    assert sim.world.terrain.snowpack is not None


def test_snapshot_and_cloned_candidate_conserve_snow_with_true_terrain():
    sim,snow=winter()
    sim.ambient_k=260.
    sim.step(.2)
    snap=copy.deepcopy(sim.to_dict())
    restored=CoupledSimulator.from_dict(snap)
    assert restored.to_dict()==snap
    candidate=sim.transactional_step(.1)
    assert sim.to_dict()==snap
    assert candidate.world.terrain.snowpack.total_water_m3>snow.total_water_m3


def test_invalid_snow_registration_and_snapshot_preflight():
    sim,snow=winter()
    with pytest.raises(ValueError):sim.register_snowpack()
    sim.world.use_native_mechanics('chrono')   # Chrono's ground follows the moving surface
    assert sim.world.mechanics_backend=='chrono'
    sim.world.use_native_mechanics('cpu')
    with pytest.raises(RuntimeError,match='snow'):
        sim.world.disable_terrain()
    bad=sim.to_dict()
    bad['world']['terrain']['snowpack']['snow_water_equivalent_m3'][0][0]=-1.
    with pytest.raises(ValueError,match='snowpack'):
        CoupledSimulator.from_dict(bad)
