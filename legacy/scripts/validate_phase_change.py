#!/usr/bin/env python3
"""T03/F04 coupled water-vapor and latent-heat reference convergence.

A 3D H2O concentration surface layer exchanges molecules with finite 2D
surface-water volume. Sensible heat in the same real HeatField3D supplies
latent J. Rate-limited saturation relaxation is compared against a 128-step
independent time-refined reference; no empirically calibrated cloud physics.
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
from systema.t_thermal.surface_vapor_phase import phase_inventory,saturation_h2o_mol_m3
from systema.w_world.world import World


def initial():
    s=SurfaceWater.flat(2,2,dx=1.)
    s.depth[:]=.1
    so=SoilWaterGrid.uniform((2,2),1.,infiltration_m_s=0.,
                            hydraulic_diffusivity_m2_s=0.)
    t=HeatField3D(
        np.full((2,2,2),300.),np.full((2,2,2),1.2),
        np.full((2,2,2),1000.),np.full((2,2,2),1e-10),1.)
    g=GasSpeciesField3D(
        (2,2,2),1.,0.,{'H2O':np.zeros((2,2,2)),
                      'O2':np.full((2,2,2),.21)})
    return ActiveRegionFieldWorld(
        World(2863),{(0,0):s},{(0,0):so},{(0,0):t},{(0,0):g})


def inventory(w):
    return phase_inventory(w.surface_tiles,w.soil_tiles,
                           w.heat_tiles,w.gas_tiles)


def run(n,source):
    sim=ActiveRegionFieldWorld.from_dict(source)
    for _ in range(n):
        sim.advance(.4/n,local_transport=True,
                    water_vapor_phase=True,phase_relaxation_s_inv=.5)
    h=sim.heat_tiles[(0,0)].temperature[:,:,0]
    gas=sim.gas_tiles[(0,0)].concentrations['H2O'][:,:,0]
    state=np.concatenate((h.ravel(),gas.ravel()))
    return sim,state


def main():
    base=initial()
    original=base.to_dict()
    baseline=inventory(base)
    reference,reference_vector=run(128,original)
    records=[]
    states={}
    for n in (4,8,16,32,64):
        simulation,vector=run(n,original)
        states[n]=vector
        inv=inventory(simulation)
        records.append(dict(
            steps=n,
            l2_error_vs_128_steps=float(np.linalg.norm(
                vector-reference_vector)),
            water_equivalent_error_m3=abs(
                inv['total_water_equivalent_m3']-
                baseline['total_water_equivalent_m3']),
            sensible_plus_latent_error_j=abs(
                inv['sensible_plus_latent_j']-
                baseline['sensible_plus_latent_j']),
            minimum_kelvin=float(simulation.heat_tiles[(0,0)].temperature.min()),
            final_surface_m3=float(
                simulation.surface_tiles[(0,0)].volume_m3),
            h2o_vapor_moles=float(
                simulation.gas_tiles[(0,0)].total_moles('H2O')),
            time_s=simulation.world.time))
    errors=[r['l2_error_vs_128_steps'] for r in records]
    checks=dict(
        temperature_vapor_evolve=(
            reference.gas_tiles[(0,0)].total_moles('H2O')>0. and
            reference.heat_tiles[(0,0)].temperature[0,0,0]<300. and
            reference.surface_tiles[(0,0)].volume_m3<.4),
        temporal_convergence=all(a>b for a,b in zip(errors,errors[1:])),
        last_refinement_ratio=errors[-1]/errors[-2]<.75,
        water_equivalent_closed=max(r['water_equivalent_error_m3']
                                    for r in records)<1e-11,
        sensible_plus_latent_closed=max(r['sensible_plus_latent_error_j']
                                        for r in records)<1e-7,
        positive_kelvin=min(r['minimum_kelvin'] for r in records)>273.15,
        world_clock_exact=all(math.isclose(r['time_s'],.4,
                                           abs_tol=1e-12)
                              for r in records),
        checkpoint_exact=ActiveRegionFieldWorld.from_dict(original).to_dict()==original,
        saturation_reference_ok=(
            .94<float(saturation_h2o_mol_m3(293.15))<.99))
    report=dict(schema=1,
                case='T03/F04 restricted surface evaporation H2O vapor latent heat',
                total_time_s=.4,
                phase_relaxation_s_inv=.5,
                reference_time_steps=128,
                records=records,checks=checks,
                all_passed=all(checks.values()),
                caveat='restricted saturation-relaxation closure, fixed 2.45 MJ/kg latent heat, no clouds, radiation or fully closed gravity of changing phase')
    out=Path('output/phase_change_validation.json')
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(report,indent=2,sort_keys=True)+'\n',
                   encoding='utf-8')
    print(json.dumps(report,indent=2,sort_keys=True))
    return 0 if report['all_passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
