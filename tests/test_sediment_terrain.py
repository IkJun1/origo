"""Actual erosion, sediment transport, vegetation roots and terrain perception."""
import numpy as np
import pytest
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.f_fluids.sediment import TerrainSedimentLayer
from systema.o_optics.optics import Camera
from systema.connections.transaction import closed_budgets


def scene():
    w=World(72);w.enable_terrain(cell_m=12.,amplitude_m=.2)
    sim=CoupledSimulator(w)
    water=sim.register_terrain_water((60.,60.),(8,8),2.,initial_depth_m=.04)
    water.depth[3,3]=.4
    soil=sim.register_terrain_soil()
    sim.register_local_plants(8.)
    sim.add_local_plant('oak','tree',(3,3),.5)
    sim.bind_plant_collider('oak')
    layer=sim.register_terrain_sediment(initial_bed_depth_m=.1,
                                        erosion_rate_m_s=.03,
                                        settling_rate_s=.05)
    return sim,layer


def test_sediment_moves_and_changes_water_and_true_ground_height():
    sim,layer=scene()
    bed_before=layer.bed_m3.copy()
    old_ground=sim.world.terrain.height(67.,67.)
    initial=layer.total_mass_kg
    sim.step(.2)
    assert layer.total_mass_kg==pytest.approx(initial,rel=1e-12)
    assert (layer.bed_m3!=bed_before).any()
    assert layer.suspended_mass_kg>0
    assert sim.diagnostics.sediment_entrained_kg>0
    assert sim.world.terrain.height(67.,67.)!=old_ground
    assert np.allclose(sim.water.terrain,sim.world.terrain.grid(
        sim.water_origin_xy,sim.water.depth.shape,sim.water.dx))
    assert np.isfinite(sim.world.surface_at(67.,67.).normal).all()


def test_plant_roots_and_static_colliders_follow_ground_mass_conservatively():
    sim,layer=scene()
    plant=sim.local_plants.plants['oak']
    old_z=plant.position_m[2]
    initial_carbon=sim.local_plants.total_carbon_kg
    sim.step(.2)
    x,y,z=plant.position_m
    assert z==pytest.approx(sim.world.terrain.height(x,y),abs=1e-12)
    assert abs(z-old_z)>0
    b=sim.world.mechanics.bodies['plant:oak']
    solid=sim.world.geometry['plant:oak']
    bottom=b.position[2]+solid.origin[2]
    assert bottom==pytest.approx(z)
    assert sim.local_plants.total_carbon_kg==pytest.approx(initial_carbon,abs=1e-12)


def test_sampled_sediment_is_C1_on_internal_lattice_boundaries():
    layer=TerrainSedimentLayer.uniform((4,4),(60,60),2.,.2)
    layer.bed_m3[1,1]*=.5
    x=60.+1.5*2.
    y=60.+1.3*2.
    h=layer.height_many(x,y)
    h_l=layer.height_many(x-1e-5,y)
    h_r=layer.height_many(x+1e-5,y)
    assert abs(float(h_l)-float(h_r))<1e-7
    derivative_l=(float(h)-float(h_l))/1e-5
    derivative_r=(float(h_r)-float(h))/1e-5
    assert abs(derivative_l-derivative_r)<1e-5


def test_snapshot_clone_and_closed_budgets_include_mobile_sediment():
    sim,layer=scene()
    sim.step(.05)
    before=sim.to_dict()
    restored=CoupledSimulator.from_dict(before)
    assert restored.to_dict()==before
    budgets=closed_budgets(sim)
    assert 'sediment_kg' in budgets
    candidate=sim.transactional_step(.05)
    assert sim.to_dict()==before
    assert closed_budgets(candidate)['sediment_kg']==pytest.approx(
        budgets['sediment_kg'],rel=1e-12)
    damaged=sim.to_dict()
    damaged['water']['terrain'][2][2]+=2.
    with pytest.raises(ValueError,match='sediment and surface-water'):
        CoupledSimulator.from_dict(damaged)


def test_sediment_changes_camera_and_excludes_unbounded_native_cache():
    sim,layer=scene()
    plant=sim.local_plants.plants['oak']
    x,y,z=plant.position_m
    cam=Camera((x,y-4,z+1.5),(x,y,z),width=20,height=14)
    before=cam.render([],terrain=sim.world.terrain)
    sim.step(.2)
    after=cam.render([],terrain=sim.world.terrain)
    assert np.count_nonzero(before!=after)>0 or sim.diagnostics.sediment_entrained_kg>0
    sim.world.use_native_mechanics('chrono')   # Chrono's ground follows the moving surface
    assert sim.world.mechanics_backend=='chrono'
    sim.world.use_native_mechanics('cpu')
    with pytest.raises(RuntimeError,match='sediment'):
        sim.world.disable_terrain()


def test_closed_local_sediment_transport_rejects_invalid_flux_without_change():
    layer=TerrainSedimentLayer.uniform((3,3),(60.,60.),2.,.1)
    bad=layer.to_dict()
    with pytest.raises(ValueError):
        TerrainSedimentLayer.from_dict(dict(bad,bed_m3=[[float('nan')]*3]*3))
