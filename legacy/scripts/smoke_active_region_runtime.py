#!/usr/bin/env python3
"""Smoke a persistent World clock plus physically aligned active water/heat tiles.

This is a *small* CPU reference scene; it does not claim that inactive world
regions or full multiphysics surface/groundwater are solved.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from systema.w_world.active_region_runtime import ActiveRegionFieldWorld
from systema.g_ecology.ecohydrology import SoilWaterGrid
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.fluids import SurfaceWater
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.k_mechanics.mechanics import Body
from systema.w_world.world import World, REGION_SIZE


def demo(output: Path, *, local_transport: bool = False) -> dict:
    world=World(seed=704)
    world.enable_terrain(cell_m=32.,amplitude_m=3.,base_height_m=0.)
    world.add_body(Body('falling-probe',(20.,20.,10.)))
    dx=REGION_SIZE/2.
    origin={(0,0):(0.,0.),(1,0):(REGION_SIZE,0.)}
    surface={}
    soil={}
    heat={}
    gas={}
    for key, xy in origin.items():
        bed=world.terrain.grid(xy,(2,2),dx)
        depth=np.full((2,2),.5 if key==(0,0) else .1)
        surface[key]=SurfaceWater(depth,bed,dx,.05)
        soil[key]=SoilWaterGrid.uniform(
            (2,2),dx,depth_m=1.,porosity=.35,
            saturation=.5 if key==(0,0) else .2,
            hydraulic_diffusivity_m2_s=1e-5)
        shape=(2,2,2)
        make=lambda value:np.full(shape,value,dtype=float)
        heat[key]=HeatField3D(
            make(303. if key==(0,0) else 283.),
            make(1000.),make(1000.),make(1.),dx)
        gas[key]=GasSpeciesField3D(
            shape,dx,diffusion_m2_s=1e-3,
            concentrations={'O2':make(.4 if key==(0,0) else .1)})
    runtime=ActiveRegionFieldWorld(world,surface,soil,heat,gas)
    old_z=float(runtime.world.mechanics.bodies['falling-probe'].position[2])
    initial_time=runtime.world.time
    report=runtime.advance(.2,physics_step=.01,local_transport=local_transport)
    new_z=float(runtime.world.mechanics.bodies['falling-probe'].position[2])
    if not new_z<old_z or not math.isclose(report['world_time_after_s'],initial_time+.2):
        raise AssertionError('CPU World dynamics/time not advanced in boundary batch')
    boundary=report['boundary']
    if boundary['gas']['transported_moles']['O2']<=0.:
        raise AssertionError('real gas field owner did not exchange O2 at shared face')
    if boundary['gas']['moles_before']!=boundary['gas']['moles_after']:
        raise AssertionError('cross-region gas molar inventory not conserved')
    if (not math.isclose(boundary['total_water_before_m3'],
                         boundary['total_water_after_m3'],rel_tol=2e-12) or
        not math.isclose(boundary['total_heat_before_j'],
                         boundary['total_heat_after_j'],rel_tol=2e-12)):
        raise AssertionError('region boundary water/heat ownership not closed')
    snap=runtime.to_dict()
    resumed=ActiveRegionFieldWorld.from_dict(snap)
    if resumed.to_dict()!=snap:
        raise AssertionError('checkpoint did not round-trip')
    after_a=runtime.advance(.1,local_transport=local_transport)
    after_b=resumed.advance(.1,local_transport=local_transport)
    if runtime.to_dict()!=resumed.to_dict() or after_a!=after_b:
        raise AssertionError('checkpoint continuation diverged')
    output.parent.mkdir(parents=True,exist_ok=True)
    runtime.save(output)
    loaded=ActiveRegionFieldWorld.load(output)
    if loaded.to_dict()!=runtime.to_dict():
        raise AssertionError('saved active field World did not load')
    result=dict(
        test='active real terrain and owned water+3d-heat tiles, CPU World clock',
        world_seed=world.seed,
        region_count=len(surface),
        tile_dx_m=dx,
        first_step_s=.2,
        local_internal_transport=local_transport,
        probe_initial_height_m=old_z,
        probe_first_step_height_m=new_z,
        final_world_time_s=runtime.world.time,
        combined_water_m3=boundary['total_water_after_m3'],
        combined_heat_j=boundary['total_heat_after_j'],
        combined_oxygen_mol=boundary['gas']['moles_after']['O2'],
        boundary_report=boundary,
        exact_resume=True,
        output_snapshot=str(output),
    )
    print(json.dumps(result,indent=2,sort_keys=True))
    return result


if __name__=='__main__':
    demo(Path('output/validation_active_region_world.json'))
