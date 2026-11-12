#!/usr/bin/env python3
"""Finite-volume Boussinesq temperature -> projected MAC flow -> heat/gas.

This is a grid-refinement/closed-budget benchmark, not a validated atmospheric
CFD model. Pressure work and available gravitational potential are explicitly
UNRESOLVED, so only sensible J and species mol are claimed conserved.
"""
import json
from pathlib import Path

import numpy as np

from systema.w_world.active_region_runtime import ActiveRegionFieldWorld
from systema.g_ecology.ecohydrology import SoilWaterGrid
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.mac_fluid import IncompressibleMAC3D
from systema.f_fluids.fluids import SurfaceWater
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.w_world.world import World


def make():
    temp=np.full((2,2,2),300.)
    temp[0,0,0]=315.
    mol=np.full((2,2,2),.1)
    mol[0,0,0]=1.
    gas=GasSpeciesField3D((2,2,2),1.,0.,
        {'O2':mol,'CO2':np.full((2,2,2),.3)},
        flow=IncompressibleMAC3D((2,2,2),1.,1.2))
    return ActiveRegionFieldWorld(
        World(705),
        {(0,0):SurfaceWater.flat(2,2,dx=1.)},
        {(0,0):SoilWaterGrid.uniform(
            (2,2),1.,infiltration_m_s=0.,
            hydraulic_diffusivity_m2_s=0.)},
        {(0,0):HeatField3D(
            temp,np.full((2,2,2),1.2),
            np.full((2,2,2),1000.),
            np.full((2,2,2),1e-9),1.)},
        {(0,0):gas})


def snapshot(sim):
    return np.concatenate([
        sim.gas_tiles[(0,0)].flow.u.ravel(),
        sim.gas_tiles[(0,0)].flow.v.ravel(),
        sim.gas_tiles[(0,0)].flow.w.ravel(),
        sim.heat_tiles[(0,0)].temperature.ravel(),
        sim.gas_tiles[(0,0)].concentrations['O2'].ravel()])


def run(steps):
    sim=make()
    start_heat=sim.heat_tiles[(0,0)].energy_j
    start_gas={name:sim.gas_tiles[(0,0)].total_moles(name)
               for name in ('O2','CO2')}
    unresolved=0.
    for _ in range(steps):
        result=sim.advance(.4/steps,local_transport=True,
                           gas_heat_advection=True,thermal_buoyancy=True)
        unresolved+=sum(
            piece['unresolved_buoyancy_kinetic_delta_j']
            for piece in result['local_half_steps'])
    heat_delta=abs(sim.heat_tiles[(0,0)].energy_j-start_heat)
    gas_delta=max(abs(sim.gas_tiles[(0,0)].total_moles(k)-v)
                  for k,v in start_gas.items())
    return dict(
        steps=steps,
        max_velocity_divergence=float(sim.gas_tiles[(0,0)].flow.max_divergence),
        peak_vertical_m_s=float(np.max(np.abs(sim.gas_tiles[(0,0)].flow.w))),
        heat_budget_residual_j=heat_delta,
        gas_budget_residual_mol=gas_delta,
        unresolved_kinetic_delta_j=unresolved),snapshot(sim)


def main():
    benchmark=[]
    vectors={}
    for n in (2,4,8,16,32):
        item,vector=run(n)
        benchmark.append(item)
        vectors[n]=vector
    e=[float(np.linalg.norm(vectors[n]-vectors[32])) for n in (2,4,8,16)]
    tests=dict(
        vertical_buoyancy_present=min(r['peak_vertical_m_s'] for r in benchmark)>1e-6,
        velocity_divergence_bounded=max(r['max_velocity_divergence']
                                       for r in benchmark)<1e-9,
        heat_closed=max(r['heat_budget_residual_j']
                        for r in benchmark)<2e-7,
        gas_closed=max(r['gas_budget_residual_mol']
                       for r in benchmark)<1e-11,
        time_convergence=all(x>y for x,y in zip(e,e[1:])),
        last_refinement_ratio=e[-1]/e[-2]<.8,
        kinetic_source_visible=all(r['unresolved_kinetic_delta_j']>0
                                    for r in benchmark),
    )
    report=dict(
        schema=1,case='T01/F04 small-temperature Boussinesq MAC natural convection',
        duration_s=.4,reference_k=300.,reference_steps=32,
        spatial_shape=[2,2,2],dx_m=1.,
        runs=benchmark,reference_errors_l2=e,
        tests=tests,all_passed=all(tests.values()),
        caveat='one-way Boussinesq, unresolved fluid/gravity kinetic work; not fully energy-closed CFD')
    p=Path('output/thermal_buoyancy_validation.json')
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(report,indent=2,sort_keys=True)+'\n',
                 encoding='utf-8')
    print(json.dumps(report,indent=2,sort_keys=True))
    return 0 if report['all_passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
