#!/usr/bin/env python3
"""Connected v0.41 3D living-world benchmark with dimensional mass audits.

No fake headless backends; uses the actual reference World, static rooted
plant colliders, force-driven animal, regional weather and water routing.
"""
from __future__ import annotations
import argparse
import json
import time
import numpy as np
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.o_optics.optics import Camera
from systema.i_integration.interfaces import BodyPort
from systema.connections.stage_diagnostics import capture_stage_metrics
from systema.g_ecology.plant_colliders import DRY_BIOMASS_CARBON_FRACTION


def make_world(seed=49):
    w=World(seed);w.enable_terrain(cell_m=16.,amplitude_m=.35)
    sim=CoupledSimulator(w)
    sim.register_terrain_water((60.,60.),(8,8),2.,initial_depth_m=.04)
    sim.register_terrain_soil(saturation=.18,infiltration_m_s=1e-5,
                              hydraulic_diffusivity_m2_s=.2)
    sim.register_hydrologic_cycle(initial_atmospheric_water_m3=.75,
                                  evaporation_rate_m_s=2e-8)
    sim.register_local_plants(15.)
    sim.add_local_plant('grain','grain',(2,2),.3)
    sim.bind_plant_collider('grain',pitch_m=.1)
    sim.register_physical_animal('deer',species='deer',position=(65.,64.),
                                 stored_energy_j=9e5)
    sim.register_grazing_link('deer','grain',
                              carbon_rate_kg_s=.004,reach_m=2.5)
    sim.bind_regional_climate(0,0)
    sim.set_physical_animal_goal('deer',(65.1,64.8))
    return sim


def run(steps=300,dt=.025):
    if not isinstance(steps,int) or steps<1 or steps>20000 or not 0<dt<=.05:
        raise ValueError('living-world benchmark bounds exceeded')
    sim=make_world()
    initial_water=sim.soil_water.total_water_m3(sim.water)
    initial_carbon=sim.local_plants.total_carbon_kg
    max_w=max_c=0.
    start=time.perf_counter()
    for index in range(steps):
        sim.step(dt)
        if index%25==0 or index+1==steps:
            werr=abs(sim.soil_water.total_water_m3(sim.water)-initial_water)
            cerr=abs(sim.local_plants.total_carbon_kg-initial_carbon)
            max_w=max(max_w,werr)
            max_c=max(max_c,cerr)
            assert werr<1e-9,('world water drift',index,werr)
            assert cerr<1e-10,('world carbon drift',index,cerr)
            metrics=capture_stage_metrics(sim)
            assert np.isfinite(tuple(metrics.values())).all()
            if 'grain' in sim.plant_colliders:
                b=sim.world.mechanics.bodies['plant:grain']
                p=sim.local_plants.plants['grain']
                assert abs(b.mass-p.carbon_kg/DRY_BIOMASS_CARBON_FRACTION)<1e-10
    elapsed=time.perf_counter()-start
    candidate=CoupledSimulator.from_dict(sim.to_dict())
    twin=CoupledSimulator.from_dict(sim.to_dict())
    for _ in range(35):
        candidate.step(dt)
        twin.step(dt)
    assert candidate.to_dict()==twin.to_dict(), 'checkpoint replay divergence'
    planted=sim.local_plants.plants['grain']
    x,y,z=planted.position_m
    cam=Camera((x,y-3,z+.65),(x,y,z+.25),width=32,height=24)
    frame=BodyPort(sim.world,'animal:deer').observe(cam,
        audio_duration=.001,audio_sample_rate=4000)
    assert frame.rgb.shape==(24,32,3)
    assert np.unique(frame.rgb.reshape(-1,3),axis=0).shape[0]>2
    return dict(steps=steps,sim_time_s=sim.world.time,
                wall_time_s=elapsed,ms_per_step=1000.*elapsed/steps,
                water_error_m3=max_w,carbon_error_kg=max_c,
                body_to_biomass_mass_error_kg=(
                    0. if 'grain' not in sim.plant_colliders else
                    abs(sim.world.mechanics.bodies['plant:grain'].mass
                        -sim.local_plants.plants['grain'].carbon_kg/
                        DRY_BIOMASS_CARBON_FRACTION)),
                plant_carbon_grazed_kg=sim.diagnostics.dietary_carbon_grazed_kg,
                soil_diffusion_substeps=sim.diagnostics.soil_diffusion_substeps,
                camera_width=frame.rgb.shape[1],
                deterministic_restart=True,passed=True,
                note='CPU reduced-order physics and conservation, not experimental fidelity')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--steps',type=int,default=300)
    args=parser.parse_args()
    print(json.dumps(run(steps=args.steps),indent=2))
