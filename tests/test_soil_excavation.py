"""A work-limited loose-soil tool must move mass, never invent earth."""
import copy
import numpy as np
import pytest
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.connections.transaction import closed_budgets


def make():
    w=World(42);w.enable_terrain(amplitude_m=.4)
    sim=CoupledSimulator(w)
    water=sim.register_terrain_water((60.,60.),(6,6),2.,initial_depth_m=.1)
    sim.register_terrain_soil()
    sim.register_local_plants(2.)
    sim.add_local_plant('grain','grain',(2,2),.2)
    sim.bind_plant_collider('grain')
    sim.register_terrain_sediment(initial_bed_depth_m=.2,
                                  erosion_rate_m_s=0.)
    return sim


def test_excavation_removes_finite_real_ground_and_carries_debris_mass():
    sim=make()
    initial=sim.mobile_soil_and_debris_mass_kg()
    old=sim.world.terrain.height(65.,65.)
    removed=sim.excavate_soil((65.,65.),1.5,work_j=2e8)
    assert removed>0
    assert sim.world.debris['soil']['mass_kg']==pytest.approx(removed)
    assert sim.mobile_soil_and_debris_mass_kg()==pytest.approx(initial,rel=1e-12)
    assert sim.world.terrain.height(65.,65.)<old
    assert sim.diagnostics.terrain_excavation_work_j>0
    assert np.allclose(sim.water.terrain,sim.world.terrain.grid(
        sim.water_origin_xy,sim.water.depth.shape,sim.water.dx))


def test_placing_soil_back_restores_bed_and_named_plant_root():
    sim=make()
    plant=sim.local_plants.plants['grain']
    x,y,z=plant.position_m
    original=sim.world.terrain.height(x,y)
    old_body_height=sim.world.mechanics.bodies['plant:grain'].position[2]
    removed=sim.excavate_soil((x,y),1.5,2e8)
    assert removed>0
    lower=sim.world.terrain.height(x,y)
    assert lower<original
    restored=sim.place_soil_debris((2,2),removed)
    assert restored==removed
    assert sim.world.terrain.height(x,y)==pytest.approx(original,abs=1e-12)
    assert sim.local_plants.plants['grain'].position_m[2]==pytest.approx(original)
    assert sim.world.mechanics.bodies['plant:grain'].position[2]==pytest.approx(old_body_height)
    assert sim.world.debris['soil']['mass_kg']==pytest.approx(0.)


def test_explicit_suspended_debris_receives_finite_flow_and_settles():
    sim=make()
    mass=sim.excavate_soil((65.,65.),1.4,1e8)
    sim.place_soil_debris((2,2),mass/2.,suspended=True)
    layer=sim.world.terrain.sediment_layer
    assert layer.suspended_mass_kg==pytest.approx(mass/2.)
    initial=sim.mobile_soil_and_debris_mass_kg()
    for _ in range(20):sim.step(.1)
    assert sim.mobile_soil_and_debris_mass_kg()==pytest.approx(initial,abs=1e-10)
    assert sim.world.debris['soil']['mass_kg']==pytest.approx(mass/2.)


def test_invalid_work_outside_cell_missing_debris_leave_state_unchanged():
    sim=make()
    before=copy.deepcopy(sim.to_dict())
    with pytest.raises(ValueError):sim.excavate_soil((0.,0.),1.,1e5)
    with pytest.raises(ValueError):sim.excavate_soil((65.,65.),1.,-1.)
    with pytest.raises(ValueError):sim.excavate_soil((65.,65.),1.,1e5,tool_material='unknown')
    with pytest.raises(ValueError):sim.place_soil_debris((2,2),1.)
    assert sim.to_dict()==before


def test_moving_soil_debris_cannot_lose_momentum_on_placement():
    sim=make()
    mass=sim.excavate_soil((65.,65.),1.5,2e8)
    sim.world.debris['soil']['momentum_kg_m_s']=[1.,0.,0.]
    before=sim.to_dict()
    with pytest.raises(RuntimeError,match='momentum'):
        sim.place_soil_debris((2,2),mass)
    assert sim.to_dict()==before


def test_excavation_snapshot_and_candidate_replay_after_soil_transfer():
    sim=make()
    m=sim.excavate_soil((65.,65.),1.5,2e8)
    sim.place_soil_debris((2,2),m*.25)
    state=sim.to_dict()
    twin=CoupledSimulator.from_dict(state)
    assert twin.to_dict()==state
    accepted=sim.transactional_step(.03)
    assert sim.to_dict()==state
    assert accepted.mobile_soil_and_debris_mass_kg()==pytest.approx(
        sim.mobile_soil_and_debris_mass_kg(),abs=1e-10)
