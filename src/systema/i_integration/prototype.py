"""Runnable, inspectable System A living-world prototype.

All objects have a single authoritative state in World/CoupledSimulator.
The scenario exercises actual terrain, rigid/voxel contacts, finite water and
carbon reservoirs, individual plant and rule-driven animal bodies, and raw
RGB sensing. It is a calibrated-test *harness*, not natural-life fidelity.
"""
from __future__ import annotations

from pathlib import Path
import json
import math
import time
import numpy as np

from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.k_mechanics.mechanics import Body
from systema.m_matter.geometry import VoxelSolid
from systema.o_optics.optics import Camera
from systema.connections.transaction import closed_budgets, check_closed_budgets
from systema.connections.stage_diagnostics import capture_stage_metrics


def create_living_prototype(seed=42):
    """Build a bounded, entirely CPU executable interactive ecosystem."""
    if type(seed) is not int or seed<0 or seed>=2**32:
        raise ValueError('prototype seed must be a 32-bit unsigned integer')
    w=World(seed)
    terrain=w.enable_terrain(cell_m=24.,amplitude_m=.30)
    sim=CoupledSimulator(w)
    sim.register_terrain_water((59.,59.),(12,12),1.,initial_depth_m=.03)
    sim.register_terrain_soil(depth_m=.8,porosity=.35,saturation=.28,
                              infiltration_m_s=1e-5,
                              hydraulic_diffusivity_m2_s=.03)
    sim.register_hydrologic_cycle(initial_atmospheric_water_m3=1.,
                                  evaporation_rate_m_s=5e-8)
    sim.register_local_plants(atmospheric_carbon_kg=18.)
    sim.add_local_plant('young_tree','tree',(2,4),1.5)
    sim.bind_plant_collider('young_tree',pitch_m=.15)
    sim.add_local_plant('grass_patch','grass',(6,3),.45)
    sim.bind_plant_collider('grass_patch',pitch_m=.12)
    sim.bind_regional_climate(0,0)
    sim.enable_plant_shadows(max_distance_m=32.)
    sim.register_physical_animal('deer_1',species='deer',
                                 position=(63.,62.5),
                                 stored_energy_j=8e5)
    sim.register_grazing_link('deer_1','grass_patch',
                              carbon_rate_kg_s=.0008,reach_m=2.5)
    sim.set_physical_animal_goal('deer_1',(65.,62.5))
    log_x,log_y=64.5,65.
    log_z=terrain.height(log_x,log_y)+.24
    w.add_body(Body('log',(log_x,log_y,log_z),material='wood',static=True),
               VoxelSolid.block((.60,.30,.30),.10,'wood'))
    stone_x,stone_y=63.5,65.
    stone_z=terrain.height(stone_x,stone_y)+1.0
    w.add_body(Body('stone',(stone_x,stone_y,stone_z),
                    material='flint',radius=.20,mass=1.8))
    # A sensing-only static body is distinct from the human cognitive agent.
    camera_x,camera_y=64.,57.
    camera_z=terrain.height(camera_x,camera_y)+2.0
    w.add_body(Body('observer',(camera_x,camera_y,camera_z),
                    material='flesh',radius=.12,mass=1.,static=True))
    return sim


def prototype_camera(sim, *,width=200,height=132):
    if width<8 or height<8 or width*height>160_000:
        raise ValueError('camera resolution is outside the observer budget')
    w=sim.world
    center=w.mechanics.bodies['observer'].position
    terrain=w.terrain
    target_z=terrain.height(64.,64.)+.6
    return Camera(tuple(center+.0), (64.,64.,target_z),width=width,height=height)


def prototype_state(sim):
    """Observer-only diagnostics. NEVER expose as a System C observation."""
    w=sim.world
    body_inventory=[]
    for b in sorted(w.mechanics.bodies.values(),key=lambda x:x.id):
        body_inventory.append(dict(id=b.id,position_m=[float(v) for v in b.position],
                                   velocity_m_s=[float(v) for v in b.velocity],
                                   material=b.material,mass_kg=float(b.mass),
                                   static=bool(b.static),
                                   voxel_count=(w.geometry[b.id].occupied
                                                if b.id in w.geometry else None)))
    plant_inventory=[]
    if sim.local_plants is not None:
        for plant in sorted(sim.local_plants.plants.values(),key=lambda p:p.id):
            plant_inventory.append(dict(id=plant.id,species=plant.species,
                                         position_m=list(plant.position_m),
                                         carbon_kg=plant.carbon_kg,
                                         rigid_body_id=(sim.plant_colliders[plant.id].body_id
                                            if plant.id in sim.plant_colliders else None)))
    animals=[]
    for name,state in sorted(sim.physical_animals.items()):
        animal=w.animals[name]
        animals.append(dict(id=name,species=animal.species,
                            action=animal.action,position_m=animal.position.tolist(),
                            stored_energy_j=state.organism.stored_energy_j,
                            health=animal.health))
    metrics=capture_stage_metrics(sim)
    return dict(schema=1,time_s=w.time,seed=w.seed,
                backend=w.mechanics_backend,simulation_version='prototype-1',
                bodies=body_inventory,plants=plant_inventory,animals=animals,
                grasps=[g.to_dict() for g in w.mechanics.grasps],
                budgets=closed_budgets(sim),metrics=metrics,
                weather=dict(ambient_k=sim.ambient_k,
                             insolation=sim.local_insolation,
                             rain_rate_m_s=(sim.hydrologic_cycle.rainfall_rate_m_s
                                             if sim.hydrologic_cycle else 0.)),
                diagnostics=dict(vars(sim.diagnostics)))


def run_prototype_experiment(out, *,seed=42,steps=30,dt=.02,
                              render_size=(128,86),export_mesh=False):
    """Run, inspect, checkpoint and restart the same real 3D world.

    Write files atomically inside a caller-chosen output directory.
    No network services, model downloads or user data are required.
    """
    if type(steps) is not int or not 1<=steps<=1000:
        raise ValueError('prototype steps must be 1..1000')
    if not math.isfinite(float(dt)) or not 0<float(dt)<=.05:
        raise ValueError('prototype dt must be in (0, .05]')
    output=Path(out)
    output.mkdir(parents=True,exist_ok=True)
    sim=create_living_prototype(seed)
    cam=prototype_camera(sim,width=render_size[0],height=render_size[1])
    from PIL import Image
    Image.fromarray(cam.render(sim.world.mechanics.bodies.values(),
        sim.world.mechanics.ground_z,terrain=sim.world.terrain,
        geometry=sim.world.geometry)).save(output/'before.png')
    initial=closed_budgets(sim)
    before=prototype_state(sim)
    started=time.perf_counter()
    # Deliberately use a single copy-on-write candidate, with stage-level
    # finite validation and closed water/carbon budgets on EVERY substep.
    candidate=sim.transactional_advance(steps*dt,dt=dt,max_steps=steps)
    elapsed=time.perf_counter()-started
    check_closed_budgets(initial,closed_budgets(candidate))
    if sim.to_dict()!=create_living_prototype(seed).to_dict():
        raise AssertionError('original source state mutated during candidate run')
    Image.fromarray(cam.render(candidate.world.mechanics.bodies.values(),
        candidate.world.mechanics.ground_z,terrain=candidate.world.terrain,
        geometry=candidate.world.geometry)).save(output/'after.png')
    candidate.save(output/'checkpoint.json')
    reloaded=CoupledSimulator.load(output/'checkpoint.json')
    if reloaded.to_dict()!=candidate.to_dict():
        raise AssertionError('checkpoint failed full deterministic round-trip')
    first=reloaded.transactional_step(dt)
    second=CoupledSimulator.from_dict(candidate.to_dict()).transactional_step(dt)
    if first.to_dict()!=second.to_dict():
        raise AssertionError('two independent resumptions diverged')
    if export_mesh:
        from systema.i_integration.visualize import export_glb
        export_glb(candidate.world,output/'world.glb',
                   focus=(64.,64.),radius=10.,
                   terrain_resolution_m=.75,
                   include_region_vegetation=False)
    after=prototype_state(candidate)
    report=dict(schema=1,kind='living_prototype_experiment',
                seed=seed,steps=steps,dt_s=dt,
                elapsed_wall_s=elapsed,
                water_error_m3=after['budgets'].get('water_m3',0)-initial.get('water_m3',0),
                carbon_error_kg=after['budgets'].get('carbon_kg',0)-initial.get('carbon_kg',0),
                deterministic_checkpoint=True,
                initial=before,final=after,
                files=['before.png','after.png','checkpoint.json']+
                      (['world.glb'] if export_mesh else []),
                caveat='CPU bounded reference: internal consistency is not physical realism')
    (output/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False),
                                       encoding='utf-8')
    return report
