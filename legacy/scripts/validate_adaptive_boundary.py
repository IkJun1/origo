#!/usr/bin/env python3
"""W03/F03/T01/F04 temporal convergence of adaptive 3D/2D boundary fields.

Two well-mixed adjacent boundary cells have analytical difference decay
exp(-2 * D * t/dx^2). Only boundary transport is enabled: the in-tile
gradients stay zero by construction. No claim of 3D CFD, pressure-driven
groundwater, or real-world calibration is implied.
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
from systema.w_world.world import World

DIFFUSIVITY=1.1
DURATION_S=.9
DX_M=1.


def make():
    surface={}
    soil={}
    heat={}
    gas={}
    for x in (0,1):
        key=(x,0)
        s=.9 if x==0 else .1
        temperature=330. if x==0 else 270.
        shape=(2,2,2)
        water=SurfaceWater.flat(2,2,dx=DX_M)
        water.flow_coeff=0.
        surface[key]=water
        soil[key]=SoilWaterGrid(
            np.full((2,2),s),np.ones((2,2)),
            infiltration_m_s=0.,
            hydraulic_diffusivity_m2_s=DIFFUSIVITY)
        heat[key]=HeatField3D(
            np.full(shape,temperature),
            np.ones(shape),np.ones(shape),
            np.full(shape,DIFFUSIVITY),DX_M)
        gas[key]=GasSpeciesField3D(
            shape,DX_M,DIFFUSIVITY,{'O2':np.full(shape,s)})
    return ActiveRegionFieldWorld(World(315),surface,soil,heat,gas)


def difference_and_budget(sim):
    a=(0,0)
    b=(1,0)
    return dict(
        thermal_difference_k=float(sim.heat_tiles[a].temperature[-1,0,0]-
                                   sim.heat_tiles[b].temperature[0,0,0]),
        soil_difference_saturation=float(sim.soil_tiles[a].water_m3[-1,0]-
                                         sim.soil_tiles[b].water_m3[0,0]),
        oxygen_difference_mol_m3=float(
            sim.gas_tiles[a].concentrations['O2'][-1,0,0]-
            sim.gas_tiles[b].concentrations['O2'][0,0,0]),
        soil_total_m3=float(math.fsum(
            soil.stored_water_m3 for soil in sim.soil_tiles.values())),
        heat_total_j=float(math.fsum(
            field.energy_j for field in sim.heat_tiles.values())),
        oxygen_total_mol=float(math.fsum(
            field.total_moles('O2') for field in sim.gas_tiles.values())))


def main():
    initial=make()
    initial_budget=difference_and_budget(initial)
    auto=make()
    adaptive_report=auto.advance(DURATION_S,adaptive_boundary=True)
    steps=adaptive_report['adaptive_boundary']['substeps']
    if steps!=2:
        raise AssertionError('expected boundary explicit CFL to require two steps')
    runs=[]
    exact=math.exp(-2.*DIFFUSIVITY*DURATION_S/DX_M**2)
    for n in (2,4,8):
        sim=make()
        for _ in range(n):
            sim.advance(DURATION_S/n)
        observed=difference_and_budget(sim)
        runs.append(dict(
            time_substeps=n,
            thermal_absolute_error_k=abs(
                observed['thermal_difference_k']-60.*exact),
            soil_absolute_error_saturation=abs(
                observed['soil_difference_saturation']-.8*exact),
            oxygen_absolute_error_mol_m3=abs(
                observed['oxygen_difference_mol_m3']-.8*exact),
            water_budget_residual_m3=abs(
                observed['soil_total_m3']-initial_budget['soil_total_m3']),
            heat_budget_residual_j=abs(
                observed['heat_total_j']-initial_budget['heat_total_j']),
            oxygen_budget_residual_mol=abs(
                observed['oxygen_total_mol']-initial_budget['oxygen_total_mol'])))
        if n==steps and auto.to_dict()!=sim.to_dict():
            raise AssertionError('adaptive and explicit boundary reference diverged')

    checks={}
    for name in ('thermal_absolute_error_k',
                 'soil_absolute_error_saturation',
                 'oxygen_absolute_error_mol_m3'):
        values=[r[name] for r in runs]
        checks[name+'_refines']=values[0]>values[1]>values[2]
        checks[name+'_convergence_ratio']=values[2]/values[1]<.70
    for name,limit in (('water_budget_residual_m3',1e-11),
                       ('heat_budget_residual_j',1e-9),
                       ('oxygen_budget_residual_mol',1e-11)):
        checks[name+'_closed']=max(r[name] for r in runs)<limit
    checks['adaptive_matches_manual_2_step']=True
    checks['adaptive_time_exact']=math.isclose(auto.world.time,DURATION_S,abs_tol=1e-12)
    record=dict(schema=1,
                case='W03/F03/T01/F04 closed reference boundary integration',
                physics='explicit paired surface/soil/heat/gas owners with fixed geometry',
                duration_s=DURATION_S,diffusivity_m2_s=DIFFUSIVITY,
                dx_m=DX_M,
                analytical_two_cell_factor=exact,
                automatic_adaptive_steps=steps,
                runs=runs,checks=checks,
                all_passed=all(checks.values()),
                caveat='passive diffusive interface reference only, not Darcy/CFD/multirate spatial LOD')
    path=Path('output/adaptive_boundary_validation.json')
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(record,indent=2,sort_keys=True)+'\n',encoding='utf-8')
    print(json.dumps(record,indent=2,sort_keys=True))
    return 0 if record['all_passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
