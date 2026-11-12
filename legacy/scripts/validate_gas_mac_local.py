#!/usr/bin/env python3
"""F04 analytical donor-cell MAC vortex passive-gas advection benchmark.

The four-cell directed cycle is a continuous-time Markov transport system
dc/dt=Q*c with exact expm(Q*t) solution. Closed wall-normal velocities and a
discrete divergence-free MAC field are explicit. This does NOT demonstrate
reacting compressible CFD or bulk advection over regional boundaries.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from scipy.linalg import expm

from systema.w_world.active_region_runtime import ActiveRegionFieldWorld
from systema.g_ecology.ecohydrology import SoilWaterGrid
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.mac_fluid import IncompressibleMAC3D
from systema.f_fluids.fluids import SurfaceWater
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.w_world.world import World


def vortex():
    mac=IncompressibleMAC3D((2,2,2),dx=1.,density=1.2)
    psi=np.zeros((3,3));psi[1,1]=.3
    for z in range(2):
        for x in range(3):
            for y in range(2):
                mac.u[x,y,z]=psi[x,y+1]-psi[x,y]
        for x in range(2):
            for y in range(3):
                mac.v[x,y,z]=-(psi[x+1,y]-psi[x,y])
    return mac


def field():
    gas=np.zeros((2,2,2))
    gas[0,0,0]=1.
    return GasSpeciesField3D(
        (2,2,2),1.,0.,{'O2':gas},flow=vortex())


def result(gas):
    coords=((0,0),(1,0),(1,1),(0,1))
    return np.array([gas.concentrations['O2'][x,y,0] for x,y in coords])


def main():
    original=field()
    original_record=original.to_dict()
    flow=original.flow
    Q=np.zeros((4,4))
    speed=.3
    for i in range(4):
        Q[i,i]-=speed
        Q[(i+1)%4,i]+=speed
    state=np.zeros(4);state[0]=1.
    exact=expm(Q*1.)@state
    runs=[]
    for n in (4,8,16):
        gas=GasSpeciesField3D.from_dict(original_record)
        for _ in range(n):
            gas.step(gas.flow,1./n)
        estimate=result(gas)
        runs.append(dict(
            time_steps=n,
            l2_error_mol_m3=float(np.linalg.norm(estimate-exact)),
            total_mole_error=float(abs(gas.total_moles('O2')-1.)),
            min_concentration=float(np.min(gas.concentrations['O2'])),
            velocity_divergence_s_inv=float(gas.flow.max_divergence)))
    errors=[r['l2_error_mol_m3'] for r in runs]
    checks=dict(
        discrete_divergence_free=flow.max_divergence<1e-12,
        time_refines=errors[0]>errors[1]>errors[2],
        half_step_ratio=errors[2]/errors[1]<.8,
        moles_closed=max(r['total_mole_error'] for r in runs)<1e-11,
        no_negative_gas=min(r['min_concentration'] for r in runs)>=0.,
        flow_checkpoint_exact=GasSpeciesField3D.from_dict(
            original_record).to_dict()==original_record)

    # Real World-clock coupling through the same local-field Strang operator.
    water={(0,0):SurfaceWater.flat(2,2,1.)}
    soil={(0,0):SoilWaterGrid.uniform((2,2),1.,
               infiltration_m_s=0.,hydraulic_diffusivity_m2_s=0.)}
    heat={(0,0):HeatField3D(
          np.full((2,2,2),300.),np.ones((2,2,2)),
          np.ones((2,2,2)),np.ones((2,2,2)),1.)}
    run=ActiveRegionFieldWorld(
        World(147),water,soil,heat,{(0,0):field()})
    initial=run.to_dict()
    report=run.advance(.2,local_transport=True)
    identical=ActiveRegionFieldWorld.from_dict(initial)
    identical.advance(.2,local_transport=True)
    checks['world_clock_and_replay']=(
        math.isclose(run.world.time,.2,abs_tol=1e-12) and
        report['local_half_steps'][0]['gas_mac_flow_regions']==1 and
        run.to_dict()==identical.to_dict())
    record=dict(schema=1,
                case='F04 closed 3D incompressible MAC prescribed gas-advection reference',
                exact_cycle_generator=Q.tolist(),time_s=1.,
                reference_solution=exact.tolist(),runs=runs,
                checks=checks,all_passed=all(checks.values()),
                caveat='finite-volume gas passive advection in a closed MAC box; no solved compressible air or inter-region wind')
    path=Path('output/gas_mac_local_validation.json')
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(record,indent=2,sort_keys=True)+'\n',
                    encoding='utf-8')
    print(json.dumps(record,indent=2,sort_keys=True))
    return 0 if record['all_passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
