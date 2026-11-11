"""v0.10: closed-species sensible-energy transport and boundary enthalpy demo."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.mac_fluid import IncompressibleMAC3D
from systema.t_thermal.mixture_thermal import MOLAR_CV_J_MOL_K


def run(out='output/mixture_demo'):
    p=Path(out);p.mkdir(parents=True,exist_ok=True)
    s=CoupledSimulator(World(501))
    shape=(5,5,4);dx=.1
    flow=IncompressibleMAC3D(shape,dx,density=1.2)
    psi=np.zeros((6,6,4));psi[2,2,1]=.02
    flow.u[1:-1]=(psi[1:-1,1:]-psi[1:-1,:-1])/dx
    flow.v[:,1:-1]=-(psi[1:,1:-1]-psi[:-1,1:-1])/dx
    s.fluid_fields['air']=flow
    gas=s.register_gas_field('air',diffusion_m2_s=.002)
    gas.deposit('O2',(1,1,1),.04)
    gas.deposit('CO2',(2,2,1),.03)
    temp=np.full(shape,300.);temp[1,1,1]=520.
    heat=HeatField3D(temp,np.ones(shape),np.full(shape,80.),np.full(shape,1e-12),dx)
    s.heat_fields['temperature']=heat
    s.link_mixture_thermal_transport('air','temperature',carrier_capacity_j_m3_k=80.)
    energy_before=heat.energy_j
    mass_before=gas.total_mass_kg
    for _ in range(10):s.step(.02)
    energy_after=heat.energy_j
    mass_after=gas.total_mass_kg
    # A mass source imports sensible enthalpy at the receiving local temperature.
    arrival_temp=heat.temperature[1,1,1]
    added_mol=.015
    gas.deposit('CO2',(1,1,1),added_mol)
    before_source=heat.energy_j
    s.step(.01)
    sourced_j=added_mol*MOLAR_CV_J_MOL_K['CO2']*arrival_temp
    report=dict(model='closed_box_species_sensible_energy_v0.10',
                total_mass_before_kg=mass_before,total_mass_after_kg=mass_after,
                closed_domain_mass_error_kg=mass_after-mass_before,
                sensible_energy_before_j=energy_before,sensible_energy_after_j=energy_after,
                closed_domain_energy_error_j=energy_after-energy_before,
                species_exchange_sensible_enthalpy_j=s.diagnostics.species_exchange_sensible_enthalpy_j,
                expected_source_enthalpy_j=sourced_j,
                energy_after_source_j=heat.energy_j,
                source_energy_accounting_error_j=(heat.energy_j-before_source)-sourced_j,
                max_divergence_per_s=flow.max_divergence,
                mixture_heat_capacity_range_j_m3_k=[float(np.min(heat.density*heat.cp)),float(np.max(heat.density*heat.cp))],
                notice='Sensible internal energy only; no formation/latent enthalpy, pressure work, temperature-dependent cp or two-way density feedback. Transfer enthalpy must be debited from external sources to close the total-world energy budget.')
    (p/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    s.save(p/'world.json')
    return report
