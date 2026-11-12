#!/usr/bin/env python3
"""W04/F04: analytical countercurrent 3D interface gas transport reference.

Two equal-opposite, independent wind lanes yield zero net bulk volume
transfer per region and Z stratum. In each lane the upstream donor obeys
dc/dt = -(v/dx)*c, with solution c(t)=c(0)*exp(-v*t/dx).
This benchmark tests ONLY prescribed wind boundary advection of actual
chemical gas fields, not momentum/pressure or thermal enthalpy closure.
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


WIND_M_S=.6
TIME_S=.8


def world():
    surface,soil,heat,gas={},{},{},{}
    for x in (0,1):
        key=(x,0)
        surface[key]=SurfaceWater.flat(2,2,dx=1.)
        soil[key]=SoilWaterGrid.uniform((2,2),1.,infiltration_m_s=0.,
                                        hydraulic_diffusivity_m2_s=0.)
        heat[key]=HeatField3D(
            np.full((2,2,2),300.),np.ones((2,2,2)),
            np.full((2,2,2),1000.),np.full((2,2,2),1e-9),1.)
        oxygen=np.zeros((2,2,2))
        carbon=np.zeros((2,2,2))
        if x==0:
            oxygen[-1,0,0]=1.
            carbon[-1,0,0]=.2
        else:
            oxygen[0,1,0]=.7
            carbon[0,1,0]=1.1
        gas[key]=GasSpeciesField3D(
            (2,2,2),1.,0.,{'O2':oxygen,'CO2':carbon})
    wind=RegionalWindFace(
        (0,0),(1,0),
        ((WIND_M_S,WIND_M_S),(-WIND_M_S,-WIND_M_S)))
    return ActiveRegionFieldWorld(World(2025),surface,soil,heat,gas,
                                  wind_faces=(wind,))


def quantities(sim):
    return dict(
        O2=sum(g.total_moles('O2') for g in sim.gas_tiles.values()),
        CO2=sum(g.total_moles('CO2') for g in sim.gas_tiles.values()),
        heat_j=sum(h.energy_j for h in sim.heat_tiles.values()),
        water_m3=sum(sim.surface_tiles[k].volume_m3+
                     sim.soil_tiles[k].stored_water_m3+
                     sim.soil_tiles[k].atmospheric_water_m3
                     for k in sim.surface_tiles))


def main():
    original=world()
    base=original.to_dict()
    inventories=quantities(original)
    factor=math.exp(-WIND_M_S*TIME_S)
    expected=np.array([
        1.*factor,1.*(1.-factor),
        .7*factor,.7*(1.-factor),
        .2*factor,.2*(1.-factor),
        1.1*factor,1.1*(1.-factor),
    ])
    results=[]
    for n in (1,2,4,8,16):
        candidate=ActiveRegionFieldWorld.from_dict(base)
        for _ in range(n):
            candidate.advance(TIME_S/n,trace_face_ledger=True)
        a=candidate.gas_tiles[(0,0)]
        b=candidate.gas_tiles[(1,0)]
        actual=np.array([
            a.concentrations['O2'][-1,0,0],
            b.concentrations['O2'][0,0,0],
            b.concentrations['O2'][0,1,0],
            a.concentrations['O2'][-1,1,0],
            a.concentrations['CO2'][-1,0,0],
            b.concentrations['CO2'][0,0,0],
            b.concentrations['CO2'][0,1,0],
            a.concentrations['CO2'][-1,1,0],
        ])
        values=quantities(candidate)
        event_count=sum(e.get('domain')=='wind_gas_species'
                        for e in candidate.world.log)
        results.append(dict(
            substeps=n,
            analytical_l2_error_mol_m3=float(np.linalg.norm(actual-expected)),
            oxygen_budget_error_mol=abs(values['O2']-inventories['O2']),
            carbon_budget_error_mol=abs(values['CO2']-inventories['CO2']),
            heat_budget_error_j=abs(values['heat_j']-inventories['heat_j']),
            water_budget_error_m3=abs(values['water_m3']-inventories['water_m3']),
            face_event_count=event_count,
            world_time_s=candidate.world.time))
    err=[row['analytical_l2_error_mol_m3'] for row in results]
    checks=dict(
        temporal_convergence=all(x>y for x,y in zip(err,err[1:])),
        convergence_ratio=err[-1]/err[-2]<.75,
        species_moles_closed=max(
            max(row['oxygen_budget_error_mol'],
                row['carbon_budget_error_mol']) for row in results)<1e-11,
        sensible_energy_unchanged=max(
            row['heat_budget_error_j'] for row in results)<1e-9,
        water_unchanged=max(
            row['water_budget_error_m3'] for row in results)<1e-11,
        provenance_present=all(row['face_event_count']==4*n
                               for n,row in zip((1,2,4,8,16),results)),
        world_time_exact=all(math.isclose(row['world_time_s'],TIME_S,
                                          abs_tol=1e-12)
                             for row in results),
        snapshot_wind_immutable=(
            ActiveRegionFieldWorld.from_dict(base).to_dict()==base))
    report=dict(
        schema=1,case='W04/F04 3D regional countercurrent conservative bulk-wind tracer exchange',
        dx_m=1.,wind_m_s=WIND_M_S,duration_s=TIME_S,
        analytical_upstream_survival_factor=factor,
        exact_expected_concentrations_mol_m3=expected.tolist(),
        results=results,checks=checks,all_passed=all(checks.values()),
        limitation='prescribed volume-balanced interregion wind; no interregion solved CFD, pressure, air mass inventory or heat enthalpy transfer')
    path=Path('output/inter_region_wind_validation.json')
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(report,indent=2,sort_keys=True)+'\n',
                    encoding='utf-8')
    print(json.dumps(report,indent=2,sort_keys=True))
    return 0 if report['all_passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
