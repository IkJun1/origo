#!/usr/bin/env python3
"""T01/W04 numerical temporal convergence of the regional wind heat closure.

The physically *owned* equal-capacity heat cells undergo wind-magnitude
weighted symmetric temperature-contrast mixing. For one isolated cell pair,
d(Ta-Tb)/dt = -2*(|u|/dx)*(Ta-Tb), independently of the arbitrary absolute
temperature reference. No solved inter-region pressure or air enthalpy claim.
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
from systema.w_world.inter_region_wind import RegionalWindFace
from systema.w_world.world import World


SPEED=0.4
TIME_S=1.0


def world():
    surface,soil,heat,gas={},{},{},{}
    for x in (0,1):
        key=(x,0)
        surface[key]=SurfaceWater.flat(2,2,dx=1.)
        soil[key]=SoilWaterGrid.uniform(
            (2,2),1.,infiltration_m_s=0.,hydraulic_diffusivity_m2_s=0.)
        temp=np.full((2,2,2),300.)
        if x==0:
            temp[-1,0,:]=320.
            temp[-1,1,:]=315.
        else:
            temp[0,0,:]=280.
            temp[0,1,:]=285.
        heat[key]=HeatField3D(
            temp,np.full((2,2,2),1.2),np.full((2,2,2),1000.),
            np.full((2,2,2),1e-10),1.)
        gas[key]=GasSpeciesField3D(
            (2,2,2),1.,0.,
            {'O2':np.full((2,2,2),.4 if x==0 else .1),
             'CO2':np.full((2,2,2),.1 if x==0 else .6)})
    return ActiveRegionFieldWorld(
        World(920),surface,soil,heat,gas,
        wind_faces=(RegionalWindFace((0,0),(1,0),
            ((SPEED,SPEED),(-SPEED,-SPEED))),))


def inventory(w):
    return {
        'heat_j':math.fsum(h.energy_j for h in w.heat_tiles.values()),
        'oxygen_mol':math.fsum(g.total_moles('O2') for g in w.gas_tiles.values()),
        'co2_mol':math.fsum(g.total_moles('CO2') for g in w.gas_tiles.values())}


def main():
    start=world()
    original=start.to_dict()
    before=inventory(start)
    analytical_factor=math.exp(-2*SPEED*TIME_S)
    expected=np.array([
        300.+20.*analytical_factor,300.-20.*analytical_factor,
        300.+15.*analytical_factor,300.-15.*analytical_factor])
    outputs=[]
    for n in (1,2,4,8,16):
        w=ActiveRegionFieldWorld.from_dict(original)
        for _ in range(n):
            w.advance(TIME_S/n,wind_heat_exchange=True,
                      trace_face_ledger=True)
        a=w.heat_tiles[(0,0)].temperature
        b=w.heat_tiles[(1,0)].temperature
        observed=np.array([a[-1,0,0],b[0,0,0],a[-1,1,0],b[0,1,0]])
        current=inventory(w)
        events=[e for e in w.world.log if e.get('domain')=='wind_sensible_heat']
        outputs.append(dict(
            temporal_steps=n,
            analytical_temperature_error_l2_k=float(
                np.linalg.norm(observed-expected)),
            energy_residual_j=abs(current['heat_j']-before['heat_j']),
            oxygen_residual_mol=abs(current['oxygen_mol']-before['oxygen_mol']),
            co2_residual_mol=abs(current['co2_mol']-before['co2_mol']),
            wind_heat_event_count=len(events),
            minimum_absolute_temperature_k=float(
                min(h.temperature.min() for h in w.heat_tiles.values())),
            world_time_s=w.world.time))
    error=[r['analytical_temperature_error_l2_k'] for r in outputs]
    tests=dict(
        temporal_convergence=all(x>y for x,y in zip(error,error[1:])),
        last_ratio=error[-1]/error[-2]<.7,
        closed_energy=max(r['energy_residual_j'] for r in outputs)<1e-7,
        closed_gas=max(max(r['oxygen_residual_mol'],r['co2_residual_mol'])
                       for r in outputs)<1e-11,
        positive_temperature=min(r['minimum_absolute_temperature_k']
                                 for r in outputs)>0.,
        event_count=all(r['wind_heat_event_count']==n
                        for n,r in zip((1,2,4,8,16),outputs)),
        world_clock=all(math.isclose(r['world_time_s'],TIME_S,
                                      abs_tol=1e-12)
                        for r in outputs),
        stable_serialization=ActiveRegionFieldWorld.from_dict(original).to_dict()==original)
    result=dict(
        schema=1,case='T01/W04 real region boundary sensible energy mixing',
        wind_m_s=SPEED,dx_m=1.,time_s=TIME_S,
        analytical_pair_temperature_k=expected.tolist(),
        factor=analytical_factor,outputs=outputs,
        tests=tests,all_passed=all(tests.values()),
        limits='External balanced wind controls symmetric thermal mixing strength; no solved inter-region air mass, pressure, or enthalpy advection')
    path=Path('output/wind_heat_exchange_validation.json')
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2,sort_keys=True))
    return 0 if result['all_passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
