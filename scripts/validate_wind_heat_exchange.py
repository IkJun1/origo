#!/usr/bin/env python3
"""Independent 2-cell analytical solution for wind-speed thermal interface mixing.

For two finite-volume cells with equal homogeneous thermal capacity, paired
symmetric exchange Q = (|v| dt/dx) C (Ta-Tb) leads to the ODE:
   d(Ta-Tb)/dt = -2 |v|/dx (Ta-Tb)
so the exact difference decays as exp(-2|v| t/dx). This is NOT enthalpy
advection; it is a conservative reduced-order eddy-mixing closure.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from systema.active_region_runtime import ActiveRegionFieldWorld
from systema.ecohydrology import SoilWaterGrid
from systema.field_solvers import HeatField3D
from systema.fluids import SurfaceWater
from systema.gas_transport import GasSpeciesField3D
from systema.inter_region_wind import RegionalWindFace
from systema.world import World


VELOCITY_M_S=.4
TIME_S=.8


def world():
    sw,soil,heat,gas={},{},{},{}
    for x in (0,1):
        key=(x,0)
        sw[key]=SurfaceWater.flat(2,2,dx=1.)
        soil[key]=SoilWaterGrid.uniform(
            (2,2),1.,infiltration_m_s=0.,
            hydraulic_diffusivity_m2_s=0.)
        t=np.full((2,2,2),300.)
        if x==0:
            t[-1,0,0]=320.
            t[-1,1,0]=290.
        else:
            t[0,0,0]=300.
            t[0,1,0]=310.
        heat[key]=HeatField3D(
            t,np.ones((2,2,2)),np.full((2,2,2),1000.),
            np.full((2,2,2),1e-12),1.)
        oxygen=np.zeros((2,2,2))
        oxygen[-1 if x==0 else 0,0 if x==0 else 1,0]=1.
        gas[key]=GasSpeciesField3D(
            (2,2,2),1.,0.,{'O2':oxygen,
                           'CO2':np.full((2,2,2),.1)})
    wind=(RegionalWindFace(
        (0,0),(1,0),
        ((VELOCITY_M_S,VELOCITY_M_S),
         (-VELOCITY_M_S,-VELOCITY_M_S))),)
    return ActiveRegionFieldWorld(World(4567),sw,soil,heat,gas,wind_faces=wind)


def inventory(sim):
    return dict(
        heat_j=math.fsum(t.energy_j for t in sim.heat_tiles.values()),
        oxygen_mol=math.fsum(g.total_moles('O2') for g in sim.gas_tiles.values()),
        carbon_mol=math.fsum(g.total_moles('CO2') for g in sim.gas_tiles.values()),
        water_m3=math.fsum(sim.surface_tiles[k].volume_m3+
                          sim.soil_tiles[k].stored_water_m3+
                          sim.soil_tiles[k].atmospheric_water_m3
                          for k in sim.surface_tiles))


def main():
    origin=world()
    before=origin.to_dict()
    initial=inventory(origin)
    final_delta=20.*math.exp(-2.*VELOCITY_M_S*TIME_S)
    # Both sampled lane differences are defined donor-hot minus receiver-cold:
    # lane 0 uses A-B (320-300=+20), lane 1 uses B-A (310-290=+20).
    # The wind sign reverses, but the temperature-difference reference
    # does not: its physical initial value is +20 K in BOTH lanes.
    expected=np.array([final_delta,final_delta])
    rows=[]
    for n in (1,2,4,8,16):
        sim=ActiveRegionFieldWorld.from_dict(before)
        for _ in range(n):
            sim.advance(TIME_S/n,wind_heat_exchange=True,
                        trace_face_ledger=True)
        a=sim.heat_tiles[(0,0)].temperature
        b=sim.heat_tiles[(1,0)].temperature
        diff=np.array([
            a[-1,0,0]-b[0,0,0],
            b[0,1,0]-a[-1,1,0]])
        now=inventory(sim)
        events=[e for e in sim.world.log
                if e.get('domain')=='wind_heat_exchange']
        rows.append(dict(
            substeps=n,
            heat_difference_l2_error_k=float(np.linalg.norm(diff-expected)),
            heat_budget_residual_j=abs(now['heat_j']-initial['heat_j']),
            oxygen_budget_residual_mol=abs(
                now['oxygen_mol']-initial['oxygen_mol']),
            carbon_budget_residual_mol=abs(
                now['carbon_mol']-initial['carbon_mol']),
            water_budget_residual_m3=abs(
                now['water_m3']-initial['water_m3']),
            mean_temperature_k=float(np.mean(
                [a[-1,0,0],b[0,0,0],a[-1,1,0],b[0,1,0]])),
            wind_heat_event_count=len(events),
            world_time_s=sim.world.time))
    errors=[row['heat_difference_l2_error_k'] for row in rows]
    checks=dict(
        temporal_convergence=all(x>y for x,y in zip(errors,errors[1:])),
        refinement_ratio=errors[-1]/errors[-2]<.7,
        total_sensible_energy_closed=max(
            row['heat_budget_residual_j'] for row in rows)<1e-7,
        oxygen_closed=max(row['oxygen_budget_residual_mol'] for row in rows)<1e-11,
        carbon_closed=max(row['carbon_budget_residual_mol'] for row in rows)<1e-11,
        water_closed=max(row['water_budget_residual_m3'] for row in rows)<1e-11,
        no_artificial_mean_heating=all(
            abs(row['mean_temperature_k']-305.)<1e-10 for row in rows),
        event_provenance_present=all(
            row['wind_heat_event_count']==2*row['substeps']
            for row in rows),
        full_time=all(math.isclose(row['world_time_s'],TIME_S,
                                   abs_tol=1e-12) for row in rows),
        checkpoint_replay=ActiveRegionFieldWorld.from_dict(before).to_dict()==before)
    report=dict(
        schema=1,domain='W04/T01 wind-speed-dependent closed 3D sensible heat exchange',
        formulation='symmetric homogeneous-capacity eddy heat exchange, not advective air enthalpy',
        velocity_m_s=VELOCITY_M_S,dx_m=1.,duration_s=TIME_S,
        analytical_temperature_difference_k=expected.tolist(),
        rows=rows,checks=checks,all_passed=all(checks.values()),
        caveat='wind magnitude controls symmetric thermal mixing; no bulk gas energy flow or cellwise air mass continuity solved')
    path=Path('output/wind_heat_exchange_validation.json')
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(report,indent=2,sort_keys=True)+'\n',
                    encoding='utf-8')
    print(json.dumps(report,indent=2,sort_keys=True))
    return 0 if report['all_passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
