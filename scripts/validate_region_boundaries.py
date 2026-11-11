#!/usr/bin/env python3
"""Quantitative closed-grid tests for System A active-region boundary transport.

Reports physical SI residuals, a two-reservoir analytical decay comparison,
temporal convergence and multi-domain replay. Numerical reference only:
this does not validate real groundwater or field-scale climate.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from systema.w_world.active_region_fields import exchange_active_region_fields
from systema.g_ecology.ecohydrology import SoilWaterGrid
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.w_world.gas_boundary_transport import exchange_gas_region_boundaries
from systema.f_fluids.fluids import SurfaceWater
from systema.w_world.heat_boundary_transport import exchange_heat_region_boundaries
from systema.w_world.soil_boundary_transport import exchange_soil_region_boundaries


def heat(temp: float, shape=(1,1,1), k=1.) -> HeatField3D:
    values=lambda x:np.full(shape,x,dtype=np.float64)
    return HeatField3D(values(temp),values(1.),values(1.),values(k),1.)


def soil(water: float, shape=(1,1), diffusion=.1) -> SoilWaterGrid:
    return SoilWaterGrid(np.full(shape,water),np.ones(shape),
                         hydraulic_diffusivity_m2_s=diffusion)


def thermal_reference(steps: int) -> dict:
    a,b=heat(300.),heat(200.)
    for _ in range(steps):
        exchange_heat_region_boundaries({(0,0):a,(1,0):b},duration_s=1./steps)
    measured=float(a.temperature[0,0,0]-b.temperature[0,0,0])
    exact=100.*math.exp(-2.)
    return dict(steps=steps,difference_k=measured,
                exact_difference_k=exact,error_k=abs(measured-exact),
                energy_residual_j=abs(a.energy_j+b.energy_j-500.))


def pore_reference(steps: int) -> dict:
    a,b=soil(1.),soil(0.)
    for _ in range(steps):
        exchange_soil_region_boundaries(
            {(0,0):a,(1,0):b},cell_pitch_m=1.,duration_s=1./steps)
    measured=float(a.water_m3[0,0]-b.water_m3[0,0])
    exact=math.exp(-.2)
    return dict(steps=steps,difference_saturation=measured,
                exact_difference_saturation=exact,
                error_saturation=abs(measured-exact),
                mass_residual_m3=abs(a.stored_water_m3+b.stored_water_m3-1.))


def gas_reference(steps: int) -> dict:
    a=GasSpeciesField3D((2,2,2),1.,diffusion_m2_s=.1,
                        concentrations={'O2':np.ones((2,2,2))})
    b=GasSpeciesField3D((2,2,2),1.,diffusion_m2_s=.1,
                        concentrations={'O2':np.zeros((2,2,2))})
    for _ in range(steps):
        exchange_gas_region_boundaries({(0,0):a,(1,0):b},duration_s=1./steps)
    difference=float(a.concentrations['O2'][-1,0,0]-b.concentrations['O2'][0,0,0])
    exact=math.exp(-.2)
    return dict(steps=steps,face_concentration_difference_mol_m3=difference,
                exact_difference_mol_m3=exact,
                error_mol_m3=abs(difference-exact),
                molar_residual_mol=abs(a.total_moles('O2')+b.total_moles('O2')-8.))

def combined_reference() -> dict:
    shape2=(2,2)
    def surf(w):
        return SurfaceWater(np.full(shape2,w),np.zeros(shape2),1.,.04)
    ss={(0,0):surf(.5),(1,0):surf(.1)}
    ws={(0,0):soil(.7,shape2,diffusion=.05),
        (1,0):soil(.2,shape2,diffusion=.05)}
    hs={(0,0):heat(330.,(2,2,2),k=.2),
        (1,0):heat(270.,(2,2,2),k=.2)}
    initial_w=math.fsum(ss[k].volume_m3+ws[k].stored_water_m3+
                        ws[k].atmospheric_water_m3 for k in ss)
    initial_e=math.fsum(h.energy_j for h in hs.values())
    maximum_gravity_gain_j=0.
    for _ in range(100):
        result=exchange_active_region_fields(ss,ws,hs,duration_s=.02)
        surface=result['water']['surface']
        maximum_gravity_gain_j=max(maximum_gravity_gain_j,
            surface['potential_after_j']-surface['potential_before_j'])
    ending_w=math.fsum(ss[k].volume_m3+ws[k].stored_water_m3+
                       ws[k].atmospheric_water_m3 for k in ss)
    ending_e=math.fsum(h.energy_j for h in hs.values())
    s2={k:SurfaceWater(g.depth.copy(),g.terrain.copy(),g.dx,g.flow_coeff)
        for k,g in ss.items()}
    w2={k:SoilWaterGrid.from_dict(g.to_dict()) for k,g in ws.items()}
    h2={k:HeatField3D.from_dict(g.to_dict()) for k,g in hs.items()}
    one=exchange_active_region_fields(ss,ws,hs,duration_s=.02)
    two=exchange_active_region_fields(s2,w2,h2,duration_s=.02)
    replay=one==two and all(
        np.array_equal(ss[k].depth,s2[k].depth) and
        np.array_equal(ws[k].water_m3,w2[k].water_m3) and
        np.array_equal(hs[k].temperature,h2[k].temperature) for k in ss)
    return dict(water_residual_m3=abs(ending_w-initial_w),
                heat_residual_j=abs(ending_e-initial_e),
                max_gravitational_potential_gain_j=maximum_gravity_gain_j,
                snapshot_replay_equal=replay, water_initial_m3=initial_w,
                heat_initial_j=initial_e)


def main() -> int:
    h=[thermal_reference(n) for n in (5,10,20)]
    s=[pore_reference(n) for n in (5,10,20)]
    g=[gas_reference(n) for n in (5,10,20)]
    integrated=combined_reference()
    heat_errors=[x['error_k'] for x in h]
    soil_errors=[x['error_saturation'] for x in s]
    gas_errors=[x['error_mol_m3'] for x in g]
    tests={
        'heat_time_convergence':heat_errors[0]>heat_errors[1]>heat_errors[2],
        'soil_time_convergence':soil_errors[0]>soil_errors[1]>soil_errors[2],
        'gas_time_convergence':gas_errors[0]>gas_errors[1]>gas_errors[2],
        'heat_refinement_ratio':heat_errors[2]/heat_errors[1]<.8,
        'soil_refinement_ratio':soil_errors[2]/soil_errors[1]<.8,
        'gas_refinement_ratio':gas_errors[2]/gas_errors[1]<.8,
        'reference_heat_closure_j':max(x['energy_residual_j'] for x in h)<1e-10,
        'reference_soil_closure_m3':max(x['mass_residual_m3'] for x in s)<1e-12,
        'reference_gas_closure_mol':max(x['molar_residual_mol'] for x in g)<1e-12,
        'paired_water_closure_m3':integrated['water_residual_m3']<1e-10,
        'paired_heat_closure_j':integrated['heat_residual_j']<1e-9,
        'surface_gravity_potential_nonincrease':integrated['max_gravitational_potential_gain_j']<1e-7,
        'paired_replay':integrated['snapshot_replay_equal'],
    }
    report=dict(schema=1,
                scope='closed active 3D heat / 2D saturation-diffusion / overland-water reference, not field accuracy',
                thermal=h,soil=s,gas=g,integrated=integrated,checks=tests,
                all_passed=all(tests.values()))
    path=Path('output/region_boundary_validation.json')
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(report,indent=2,sort_keys=True)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2,sort_keys=True))
    return 0 if report['all_passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
