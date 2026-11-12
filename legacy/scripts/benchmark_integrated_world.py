#!/usr/bin/env python3
"""Cross-batch long-run physics/ecology stress and deterministic restart test.

Uses real CPU mechanics, analytic terrain, closed surface/soil/atmospheric
water cycle and living physical animal. Not a continuum solver validation.
"""
from __future__ import annotations
import argparse
import json
import math
import time
import numpy as np
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.connections.stage_diagnostics import capture_stage_metrics


def build(seed=46):
    world=World(seed)
    world.enable_terrain(cell_m=32.,amplitude_m=.3)
    sim=CoupledSimulator(world)
    sim.register_terrain_water((62.,62.),(12,12),1.,initial_depth_m=.02)
    sim.register_terrain_soil(depth_m=.75,porosity=.35,saturation=.12,
                               infiltration_m_s=2e-5)
    sim.register_hydrologic_cycle(rainfall_rate_m_s=8e-6,
                                  evaporation_rate_m_s=2e-6,
                                  initial_atmospheric_water_m3=.4)
    sim.register_local_plants(atmospheric_carbon_kg=20.)
    sim.add_local_plant('tree-a','tree',(2,2),2.)
    sim.add_local_plant('grass-b','grass',(4,4),.3)
    sim.register_physical_animal('deer-a',species='deer',
                                 position=(66.,66.),stored_energy_j=8e5)
    sim.set_physical_animal_goal('deer-a',(71.,68.))
    return sim


def run(steps=400,dt=.01):
    if steps<1 or steps>10000 or not math.isfinite(dt) or dt<=0 or dt>.05:
        raise ValueError('invalid integrated stress horizon')
    sim=build()
    before_water=sim.soil_water.total_water_m3(sim.water)
    before_carbon=sim.local_plants.total_carbon_kg
    t0=time.perf_counter()
    max_water_error=0.
    max_carbon_error=0.
    for i in range(steps):
        sim.step(dt)
        if i%20==0 or i==steps-1:
            actual_water=sim.soil_water.total_water_m3(sim.water)
            actual_carbon=sim.local_plants.total_carbon_kg
            max_water_error=max(max_water_error,abs(before_water-actual_water))
            max_carbon_error=max(max_carbon_error,abs(before_carbon-actual_carbon))
            capture_stage_metrics(sim)
            assert max_water_error<1e-8,('water drift',max_water_error)
            assert max_carbon_error<1e-10,('carbon drift',max_carbon_error)
    runtime=time.perf_counter()-t0
    checkpoint=sim.to_dict()
    clone_a=CoupledSimulator.from_dict(checkpoint)
    clone_b=CoupledSimulator.from_dict(checkpoint)
    for _ in range(min(40,steps)):
        clone_a.step(dt)
        clone_b.step(dt)
    body_a=clone_a.world.mechanics.bodies['animal:deer-a']
    body_b=clone_b.world.mechanics.bodies['animal:deer-a']
    replay_error=float(np.max(np.abs(body_a.position-body_b.position)))
    assert replay_error<1e-12
    assert clone_a.local_plants.to_dict()==clone_b.local_plants.to_dict()
    return dict(steps=steps,dt_s=dt,elapsed_s=runtime,
                simulated_time_s=sim.world.time,
                mean_step_ms=runtime*1000/steps,
                max_water_balance_error_m3=max_water_error,
                max_carbon_balance_error_kg=max_carbon_error,
                replay_position_error_m=replay_error,
                native_backend='cpu',
                animal_energy_j=sim.physical_animals['deer-a'].organism.stored_energy_j,
                animal_position=sim.world.animals['deer-a'].position.tolist(),
                physical_accuracy_claim='none: finite reference domain, internal invariants only',
                passed=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--steps',type=int,default=400)
    args=parser.parse_args()
    print(json.dumps(run(steps=args.steps),indent=2))


if __name__=='__main__':
    main()
