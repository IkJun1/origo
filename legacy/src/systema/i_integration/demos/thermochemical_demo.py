"""v0.12 demonstrator: fitted reaction potential + sensible + fusion enthalpy."""
from __future__ import annotations

import json
from pathlib import Path
import numpy as np

from systema.c_chemistry.chemistry import Mixture
from systema.connections.coupling import CoupledSimulator
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.mac_fluid import IncompressibleMAC3D
from systema.m_matter.geometry import VoxelSolid
from systema.k_mechanics.mechanics import Body
from systema.c_chemistry.reactive_objects import ReactiveObject
from systema.t_thermal.thermal import PhaseWater
from systema.w_world.world import World


def run(out='output/thermochemical_demo'):
    folder=Path(out);folder.mkdir(parents=True,exist_ok=True)
    world=World(2212)
    world.mechanics.gravity[:]=0.
    world.mechanics.ground_z=-100.
    world.add_body(Body('fuel',[2.,2.,2.],material='wood'),VoxelSolid.block((.2,.2,.2),.1,'wood'))
    sim=CoupledSimulator(world)
    node=sim.register_thermal('fuel');node.temp_k=830.;node.area=0.;node.emissivity=0.
    sim.attach_reactive_object('fuel',ReactiveObject(Mixture({'WOOD':10.})))
    shape=(5,5,5);dx=.1
    sim.fluid_fields['air']=IncompressibleMAC3D(shape,dx,density=1.2)
    gas=sim.register_gas_field('air',diffusion_m2_s=0.)
    for cell in np.ndindex(shape):
        gas.deposit('O2',cell,.2*gas.cell_volume_m3)
    sim.heat_fields['heat']=HeatField3D(np.full(shape,310.),np.ones(shape),
                                         np.full(shape,80.),np.full(shape,1e-10),dx)
    sim.link_surface_exchange('fuel','air',(1.75,1.75,1.75),oxygen_flux_mol_m2_s=.08,
                              release_rate_per_s=2.,heat_field_id='heat',heat_fraction=.25)
    sim.link_mixture_thermal_transport('air','heat',80.)
    sim.link_reactive_sensible_energy('fuel','air')
    sim.enable_reactive_reference_energy()
    water=sim.register_phase_water('ice',PhaseWater(.04,0.))
    sim.link_phase_water('fuel','ice',200.)
    before=sim.tracked_reactive_thermochemical_energy_j()
    formation_before=sim.tracked_reactive_reference_energy_j()
    elements_before=sim.tracked_reactive_elements()
    for _ in range(5):sim.step(.02)
    after=sim.tracked_reactive_thermochemical_energy_j()
    max_element_error=max(abs(sim.tracked_reactive_elements().get(k,0.)-v)
                          for k,v in elements_before.items())
    output=dict(version='0.12.0',model='opt_in_reference_chemical_sensible_and_ice_fusion',
                steps=sim.diagnostics.steps,
                thermochemical_energy_initial_j=before,
                thermochemical_energy_final_j=after,
                closed_subsystem_energy_error_j=after-before,
                chemical_reference_drop_j=formation_before-sim.tracked_reactive_reference_energy_j(),
                sensible_heat_generated_j=sim.diagnostics.reaction_heat_j,
                conversion_error_j=sim.diagnostics.reference_reaction_conversion_error_j,
                phase_transfer_j=sim.diagnostics.phase_water_transfer_j,
                water_ice_fraction=water.ice_fraction,
                water_temp_k=water.temp_k,
                max_element_error_mol=max_element_error,
                limits=('Fitted energy potentials for a finite reaction network, not standard thermochemical'
                        ' formation enthalpies. Only the linked closed sensible+chemical+fusion subsystem'
                        ' is counted; no vaporization, temperature-dependent cv, pressure work, ambient'
                        ' heat exchanges, general multiphase CFD or measured material calibration.'))
    (folder/'report.json').write_text(json.dumps(output,indent=2),encoding='utf-8')
    sim.save(folder/'world.json')
    return output
