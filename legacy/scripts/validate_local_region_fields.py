#!/usr/bin/env python3
"""Quantitative 3D local heat, gas and 2D soil diffusion reference.

A closed two-slab problem gives the exact concentration/temperature
difference decay exp(-2*D*t/dx²). Surface water is present with zero
depth and no external forcing; this experiment does NOT validate
full 3D groundwater or fluid/momentum coupling.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from systema.g_ecology.ecohydrology import SoilWaterGrid
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.fluids import SurfaceWater
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.w_world.local_region_fields import integrate_local_region_fields


def two_slab(nsteps):
    shape=(2,2,2)
    temp=np.full(shape,280.)
    temp[0,:,:]=320.
    conc=np.zeros(shape)
    conc[0,:,:]=1.
    soil_water=np.zeros((2,2))
    soil_water[0,:]=1.
    surface={(0,0):SurfaceWater.flat(2,2,dx=1.)}
    soil={(0,0):SoilWaterGrid(soil_water,np.ones((2,2)),
                              infiltration_m_s=0.,
                              hydraulic_diffusivity_m2_s=.1)}
    heat={(0,0):HeatField3D(temp,np.ones(shape),
                             np.ones(shape),np.full(shape,.1),1.)}
    gas={(0,0):GasSpeciesField3D(
        shape,1.,.1,concentrations={'O2':conc})}
    initial_water=soil[(0,0)].stored_water_m3
    initial_heat=heat[(0,0)].energy_j
    initial_gas=gas[(0,0)].total_moles('O2')
    for _ in range(nsteps):
        integrate_local_region_fields(surface,soil,heat,
                                       duration_s=1./nsteps,gas=gas)
    expected=math.exp(-.2)
    dt=float(heat[(0,0)].temperature[0,0,0]-
             heat[(0,0)].temperature[1,0,0])
    dw=float(soil[(0,0)].water_m3[0,0]-soil[(0,0)].water_m3[1,0])
    dg=float(gas[(0,0)].concentrations['O2'][0,0,0]-
             gas[(0,0)].concentrations['O2'][1,0,0])
    assert dt>0 and dw>0 and dg>0
    return dict(steps=nsteps,
                thermal_error_k=abs(dt-40.*expected),
                soil_error_saturation=abs(dw-expected),
                oxygen_error_mol_m3=abs(dg-expected),
                water_residual_m3=abs(soil[(0,0)].stored_water_m3-initial_water),
                energy_residual_j=abs(heat[(0,0)].energy_j-initial_heat),
                oxygen_residual_mol=abs(gas[(0,0)].total_moles('O2')-initial_gas))


def main():
    tests=[two_slab(n) for n in (5,10,20)]
    errs=lambda k:[r[k] for r in tests]
    check={}
    for k in ('thermal_error_k','soil_error_saturation',
              'oxygen_error_mol_m3'):
        values=errs(k)
        check[k+'_converges']=values[0]>values[1]>values[2]
        check[k+'_refinement_ratio']=values[2]/values[1]<.8
    check.update({
        'water_closed':max(errs('water_residual_m3'))<1e-11,
        'heat_closed':max(errs('energy_residual_j'))<1e-9,
        'gas_closed':max(errs('oxygen_residual_mol'))<1e-11,
    })
    report=dict(schema=1,
                scope='closed local finite-grid diffusion time convergence; no real groundwater/CFD claims',
                duration_s=1.,diffusion_m2_s=.1,cell_pitch_m=1.,
                exact_two_slab_decay_factor=math.exp(-.2),
                runs=tests,checks=check,all_passed=all(check.values()))
    path=Path('output/local_region_validation.json')
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(report,indent=2,sort_keys=True)+'\n',
                    encoding='utf-8')
    print(json.dumps(report,indent=2,sort_keys=True))
    return 0 if report['all_passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
