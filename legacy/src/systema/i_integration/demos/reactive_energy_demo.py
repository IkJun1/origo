"""v0.11: moving reactive voxel with explicitly paired gas sensible-energy transfers."""
from __future__ import annotations

import json
from pathlib import Path
import numpy as np

from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.m_matter.geometry import VoxelSolid
from systema.c_chemistry.chemistry import Mixture
from systema.c_chemistry.reactive_objects import ReactiveObject
from systema.connections.coupling import CoupledSimulator
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.mac_fluid import IncompressibleMAC3D


def run(out='output/reactive_energy_demo'):
    destination=Path(out);destination.mkdir(parents=True,exist_ok=True)
    world=World(611)
    world.mechanics.gravity[:]=0.
    world.mechanics.ground_z=-100.
    world.add_body(Body('fuel',[2,2,2],material='wood'),VoxelSolid.block((.2,.2,.2),.1,'wood'))
    sim=CoupledSimulator(world)
    node=sim.register_thermal('fuel');node.temp_k=830.;node.area=0.;node.emissivity=0.
    sim.ambient_k=830.
    sim.attach_reactive_object('fuel',ReactiveObject(Mixture({'WOOD':10.})))
    shape=(5,5,5);dx=.1
    flow=IncompressibleMAC3D(shape,dx,density=1.2)
    sim.fluid_fields['air']=flow
    gas=sim.register_gas_field('air',diffusion_m2_s=0.)
    for cell in np.ndindex(shape):gas.deposit('O2',cell,.2*gas.cell_volume_m3)
    heat=HeatField3D(np.full(shape,310.),np.ones(shape),np.full(shape,80.),np.full(shape,1e-10),dx)
    sim.heat_fields['heat']=heat
    sim.link_surface_exchange('fuel','air',(1.75,1.75,1.75),oxygen_flux_mol_m2_s=.08,
                               release_rate_per_s=2.,product_species=('CO2','H2O'),
                               heat_field_id='heat',heat_fraction=.25)
    sim.link_mixture_thermal_transport('air','heat',80.)
    sim.link_reactive_sensible_energy('fuel','air')
    before=sim.tracked_reactive_sensible_energy_j()
    elements_before=sim.tracked_reactive_elements()
    original_temperature=node.temp_k
    for _ in range(4):sim.step(.02)
    after=sim.tracked_reactive_sensible_energy_j()
    chemical_source=sim.diagnostics.reaction_heat_j
    residual=after-before-chemical_source
    element_error=max(abs(sim.tracked_reactive_elements().get(k,0.)-n) for k,n in elements_before.items())
    result=dict(version='0.11.0',model='opt_in_parcel_grid_sensible_energy',
                step_count=sim.diagnostics.steps,temperature_initial_k=original_temperature,
                temperature_final_k=node.temp_k,energy_initial_j=before,energy_final_j=after,
                chemical_source_j=chemical_source,energy_residual_j=residual,
                reported_incremental_residual_j=sim.diagnostics.reactive_sensible_energy_residual_j,
                gas_sensible_from_grid_j=sim.diagnostics.reactive_sensible_from_grid_j,
                gas_sensible_to_grid_j=sim.diagnostics.reactive_sensible_into_grid_j,
                co2_released_mol=gas.total_moles('CO2'),
                maximum_element_error_mol=element_error,
                notice='Subsytem sensible-energy ledger only; chemical heat is an explicit source; no formation/latent enthalpy, gas pressure work, density feedback or ambient energy closure.')
    (destination/'report.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    sim.save(destination/'world.json')
    return result
