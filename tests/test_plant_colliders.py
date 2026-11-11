"""One plant carbon owner drives static visible collision and rooted growth."""
import copy
import numpy as np
import pytest
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.k_mechanics.mechanics import Body
from systema.i_integration.interfaces import BodyPort
from systema.o_optics.optics import Camera
from systema.g_ecology.plant_colliders import DRY_BIOMASS_CARBON_FRACTION


def build():
    w=World(11);w.enable_terrain(amplitude_m=.2)
    sim=CoupledSimulator(w)
    sim.register_terrain_water((60.,60.),(6,6),2.,initial_depth_m=.1)
    sim.register_terrain_soil()
    sim.register_local_plants(30.)
    sim.add_local_plant('tree','tree',(2,2),2.)
    return sim


def test_real_plant_mass_root_and_collision_shape_share_carbon():
    sim=build()
    link=sim.bind_plant_collider('tree',pitch_m=.12)
    b=sim.world.mechanics.bodies[link.body_id]
    shape=sim.world.geometry[link.body_id]
    plant=sim.local_plants.plants['tree']
    assert b.static and shape.occupied>0
    assert b.mass==pytest.approx(plant.carbon_kg/DRY_BIOMASS_CARBON_FRACTION)
    bottom=b.position[2]+shape.origin[2]
    assert bottom==pytest.approx(plant.position_m[2],abs=1e-12)
    assert np.allclose(b.position[:2],plant.position_m[:2])
    with pytest.raises(ValueError,match='duplicate'):sim.bind_plant_collider('tree')


def test_plant_growth_updates_rigid_mass_without_duplicate_source():
    sim=build();sim.bind_plant_collider('tree',pitch_m=.1)
    initial=sim.local_plants.total_carbon_kg
    before_mass=sim.world.mechanics.bodies['plant:tree'].mass
    for _ in range(10):sim.step(5.)
    new_stock=sim.local_plants.plants['tree'].carbon_kg
    assert new_stock>2.
    assert sim.world.mechanics.bodies['plant:tree'].mass>before_mass
    assert sim.world.mechanics.bodies['plant:tree'].mass==pytest.approx(
        new_stock/DRY_BIOMASS_CARBON_FRACTION)
    assert sim.local_plants.total_carbon_kg==pytest.approx(initial,abs=1e-11)


def test_partial_wear_and_fracture_refused_to_prevent_dangling_plant_biomass():
    sim=build();link=sim.bind_plant_collider('tree')
    state=sim.world.to_dict()
    with pytest.raises(RuntimeError,match='carbon-aware'):
        sim.world.engrave(link.body_id,(0,0,0),.5,1e10,'iron')
    with pytest.raises(RuntimeError,match='carbon-aware'):
        sim.world.engrave_surface(link.body_id,0,0,.5,1e10,'iron')
    with pytest.raises(RuntimeError,match='orphan coupled'):
        sim.world.fracture(link.body_id,(0,0,0),(1,0,0),1e10)
    assert sim.world.to_dict()==state


def test_rgb_bodyport_observes_real_living_plant_shape_and_changes_after_depletion():
    sim=build();link=sim.bind_plant_collider('tree',pitch_m=.15)
    p=sim.local_plants.plants['tree']
    x,y,z=p.position_m
    sim.world.add_body(Body('observer',(x,y-3,z+.3),radius=.1))
    camera=Camera((x,y-3.5,z+.5),(x,y,z+.4),width=61,height=41)
    camera_port=BodyPort(sim.world,'observer')
    original=camera_port.observe(camera,audio_duration=.001).rgb
    sim.local_plants.plants['tree'].carbon_kg=0.
    sim._sync_plant_colliders()
    removed=camera_port.observe(camera,audio_duration=.001).rgb
    assert link.plant_id not in sim.plant_colliders
    assert link.body_id not in sim.world.geometry
    assert np.count_nonzero(original!=removed)>0


def test_snapshot_and_transaction_preserve_plant_carbon_mapped_to_same_physics():
    sim=build();sim.bind_plant_collider('tree')
    for _ in range(4):sim.step(.05)
    snapshot=copy.deepcopy(sim.to_dict())
    restored=CoupledSimulator.from_dict(snapshot)
    assert restored.to_dict()==snapshot
    candidate=sim.transactional_step(.05)
    assert sim.to_dict()==snapshot
    assert candidate.world.mechanics.bodies['plant:tree'].mass==pytest.approx(
        candidate.local_plants.plants['tree'].carbon_kg/DRY_BIOMASS_CARBON_FRACTION)
    corrupted=copy.deepcopy(snapshot)
    corrupted['plant_colliders']['tree']['body_id']='missing'
    with pytest.raises(ValueError,match='physical owner'):CoupledSimulator.from_dict(corrupted)


def test_collision_with_rooted_plant_has_actual_voxel_narrowphase():
    from systema.k_mechanics.voxel_contacts import voxel_sphere_contact
    sim=build();sim.bind_plant_collider('tree',pitch_m=.1)
    static=sim.world.mechanics.bodies['plant:tree']
    plantshape=sim.world.geometry['plant:tree']
    sphere=Body('stone',static.position+np.array([.10,0.,0.]),radius=.10)
    assert voxel_sphere_contact(static,plantshape,sphere) is not None


def test_plant_dynamic_impact_preserves_carbon_and_does_not_halt_simulator():
    from systema.k_mechanics.mechanics import Contact
    sim=build();link=sim.bind_plant_collider('tree',pitch_m=.1)
    body=sim.world.mechanics.bodies[link.body_id]
    before=sim.local_plants.total_carbon_kg
    mass=body.mass
    c=Contact('projectile',link.body_id,10000.,body.position.copy(),
              np.array([1.,0.,0.]),-4.,'iron','wood')
    sim.world.add_body(Body('projectile',body.position+[.6,0,0],
                            radius=.1,mass=2.,material='iron'))
    sim._contacts_to_wear([c])
    assert body.mass==mass
    assert sim.local_plants.total_carbon_kg==before
    assert sim.world.geometry[link.body_id].occupied>0
    assert sim.diagnostics.eroded_mass_kg==0.
