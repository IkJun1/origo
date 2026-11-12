"""Conserved plant carbon with actual geometry-conditioned direct sunlight."""
import copy
import numpy as np
import pytest
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.k_mechanics.mechanics import Body
from systema.m_matter.geometry import VoxelSolid
from systema.o_optics.sunlight import light_factors


def garden():
    w=World(95);w.enable_terrain(amplitude_m=0.)
    sim=CoupledSimulator(w)
    sim.register_terrain_water((60,60),(8,8),2.,initial_depth_m=.1)
    sim.register_terrain_soil()
    sim.register_local_plants(10.)
    sim.add_local_plant('shade','grass',(2,2),.5)
    sim.add_local_plant('clear','grass',(4,2),.5)
    sim.enable_plant_shadows((0,0,1),max_distance_m=8.,diffuse_fraction=.1)
    return sim


def test_physical_overhead_sphere_blocks_only_the_correct_plant():
    sim=garden()
    z=sim.world.terrain.height(65,65)
    sim.world.add_body(Body('canopy',(65,65,z+2),radius=.5,static=True,
                            material='wood'))
    factors=sim._plant_light_factors()
    assert factors=={'clear':1.,'shade':.1}
    before=sim.local_plants.total_carbon_kg
    sim._water_step(200.)
    shade=sim.local_plants.plants['shade'].carbon_kg
    clear=sim.local_plants.plants['clear'].carbon_kg
    assert clear>shade
    assert sim.local_plants.total_carbon_kg==pytest.approx(before,abs=1e-12)


def test_occupied_voxel_body_shades_only_when_sunray_intersects_real_cells():
    sim=garden()
    z=sim.world.terrain.height(65,65)
    solid=VoxelSolid.block((.2,.2,.2),.1,'wood')
    sim.world.add_body(Body('solid',(65.7,65,z+2),material='wood',static=True),solid)
    assert sim._plant_light_factors()['shade']==1.
    sim.world.mechanics.bodies['solid'].position[0]=65.
    assert sim._plant_light_factors()['shade']==.1


def test_own_plant_collider_does_not_self_shadow_below_stem():
    sim=garden()
    sim.bind_plant_collider('shade',pitch_m=.1)
    assert sim._plant_light_factors()['shade']==1.


def test_snapshot_clone_and_invalid_light_profile():
    sim=garden()
    sim.world.add_body(Body('canopy',(65,65,2),radius=.5,static=True,
                            material='wood'))
    saved=copy.deepcopy(sim.to_dict())
    assert CoupledSimulator.from_dict(saved).to_dict()==saved
    candidate=sim.transactional_step(.02)
    assert sim.to_dict()==saved
    assert candidate.sunlight_boundary==sim.sunlight_boundary
    with pytest.raises(ValueError,match='above horizon'):
        sim.enable_plant_shadows((0,0,-1))
    with pytest.raises(ValueError):
        sim.enable_plant_shadows((0,0,1),diffuse_fraction=2.)
    assert sim.to_dict()==saved


def test_plant_growth_input_does_not_accept_hidden_or_nonfinite_light_factors():
    sim=garden()
    stock=sim.local_plants.to_dict()
    with pytest.raises(ValueError,match='light factor'):
        sim.local_plants.step(sim.soil_water,1.,per_plant_insolation={'ghost':.1})
    with pytest.raises(ValueError,match='light factor'):
        sim.local_plants.step(sim.soil_water,1.,per_plant_insolation={'shade':float('nan')})
    assert sim.local_plants.to_dict()==stock
