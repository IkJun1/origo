#!/usr/bin/env python3
"""T01/F04 closed vortex: independent expm analytical temperature reference."""
from __future__ import annotations

import json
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


def make():
    mac=IncompressibleMAC3D((2,2,2),1.,1.2)
    psi=np.zeros((3,3))
    psi[1,1]=.3
    for z in (0,1):
        for x in range(3):
            for y in range(2):
                mac.u[x,y,z]=psi[x,y+1]-psi[x,y]
        for x in range(2):
            for y in range(3):
                mac.v[x,y,z]=-(psi[x+1,y]-psi[x,y])
    t=np.full((2,2,2),300.)
    t[0,0,0]+=40.
    oxygen=np.full((2,2,2),.1)
    oxygen[0,0,0]+=.8
    return ActiveRegionFieldWorld(
        World(2056),
        {(0,0):SurfaceWater.flat(2,2,dx=1.)},
        {(0,0):SoilWaterGrid.uniform(
            (2,2),1.,infiltration_m_s=0.,hydraulic_diffusivity_m2_s=0.)},
        {(0,0):HeatField3D(
            t,np.full((2,2,2),1.2),
            np.full((2,2,2),1000.),np.full((2,2,2),1e-12),1.)},
        {(0,0):GasSpeciesField3D(
            (2,2,2),1.,0.,
            {'O2':oxygen,'CO2':np.full((2,2,2),.3)},flow=mac)})


def main():
    coords=((0,0),(1,0),(1,1),(0,1))
    Q=np.zeros((4,4))
    for i in range(4):
        Q[i,i]-=.3
        Q[(i+1)%4,i]+=.3
    disturbance=np.zeros(4)
    disturbance[0]=40.
    analytical=300.+expm(Q)@disturbance
    initial=make()
    checkpoint=initial.to_dict()
    initial_energy=initial.heat_tiles[(0,0)].energy_j
    initial_species={s:initial.gas_tiles[(0,0)].total_moles(s)
                     for s in ('O2','CO2')}
    runs=[]
    for n in (2,4,8,16):
        state=ActiveRegionFieldWorld.from_dict(checkpoint)
        for _ in range(n):
            state.advance(1./n,local_transport=True,gas_heat_advection=True)
        thermal=state.heat_tiles[(0,0)]
        sampled=np.array([thermal.temperature[x,y,0] for x,y in coords])
        runs.append(dict(
            time_steps=n,
            temperature_l2_error_k=float(np.linalg.norm(sampled-analytical)),
            energy_residual_j=float(abs(thermal.energy_j-initial_energy)),
            species_mole_residual_mol=float(max(
                abs(state.gas_tiles[(0,0)].total_moles(s)-value)
                for s,value in initial_species.items())),
            min_temperature_k=float(thermal.temperature.min())))
    errs=[r['temperature_l2_error_k'] for r in runs]
    checks=dict(
        time_convergence=all(a>b for a,b in zip(errs,errs[1:])),
        convergence_ratio=errs[-1]/errs[-2]<.8,
        energy_closed=max(r['energy_residual_j'] for r in runs)<2e-7,
        gas_closed=max(r['species_mole_residual_mol'] for r in runs)<1e-11,
        positive_kelvin=min(r['min_temperature_k'] for r in runs)>0.,
        snapshot_identical=(
            ActiveRegionFieldWorld.from_dict(checkpoint).to_dict()==checkpoint))
    result=dict(
        schema=1,case='T01/F04 3D MAC prescribed flow carrying sensible heat',
        model='2x2x2 incompressible closed vortex, homogeneous volumetric heat capacity',
        analytical_4cell_generator_per_s=Q.tolist(),
        analytical_temperature_k=analytical.tolist(),
        duration_s=1.,runs=runs,checks=checks,all_passed=all(checks.values()),
        limitation='no compressible air, buoyancy feedback, variable heat capacity, or advective region wind')
    path=Path('output/gas_heat_advection_validation.json')
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n',
                    encoding='utf-8')
    print(json.dumps(result,indent=2,sort_keys=True))
    return 0 if result['all_passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
