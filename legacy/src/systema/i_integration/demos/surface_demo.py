"""v0.9: moving finite voxel interface + passive gas thermal transport demo."""
from __future__ import annotations

import json
from pathlib import Path
import numpy as np
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.m_matter.geometry import VoxelSolid
from systema.connections.coupling import CoupledSimulator
from systema.c_chemistry.chemistry import Mixture
from systema.c_chemistry.reactive_objects import ReactiveObject
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.mac_fluid import IncompressibleMAC3D


def run(out='output/surface_demo'):
    output = Path(out)
    output.mkdir(parents=True, exist_ok=True)
    world = World(291)
    world.mechanics.gravity[:] = 0.
    world.mechanics.ground_z = -100.
    solid = VoxelSolid.block((.2,.2,.2), .05, 'wood')
    body = world.add_body(Body('wood', position=[2.,2.,2.],material='wood'), solid)
    sim = CoupledSimulator(world)
    node = sim.register_thermal('wood')
    node.temp_k = 850.
    node.area = 0.
    node.emissivity = 0.
    sim.ambient_k = 850.
    sim.attach_reactive_object('wood', ReactiveObject(Mixture({'WOOD':10.})))
    flow = IncompressibleMAC3D((6,6,6), .1, density=1.2)
    # Divergence-free whirl from a small interior stream function.
    stream = np.zeros((7,7,6))
    stream[2,2,3] = .01
    flow.u[1:-1] = (stream[1:-1,1:] - stream[1:-1,:-1]) / flow.dx
    flow.v[:,1:-1] = -(stream[1:,:, :][:,1:-1] - stream[:-1,:,:][:,1:-1]) / flow.dx
    sim.fluid_fields['air'] = flow
    gas = sim.register_gas_field('air', diffusion_m2_s=1e-4)
    for cell in np.ndindex(flow.shape):
        gas.deposit('O2', cell, .02)
    temp = HeatField3D(np.full(flow.shape, 300.), np.full(flow.shape, 1.2),
                       np.full(flow.shape, 1000.), np.full(flow.shape, 1e-6), flow.dx)
    sim.heat_fields['air_heat'] = temp
    link = sim.link_surface_exchange('wood','air',(1.7,1.7,1.7),
                                     oxygen_flux_mol_m2_s=.08,
                                     release_rate_per_s=10.,
                                     heat_field_id='air_heat',heat_fraction=.7)
    sim.link_gas_heat_advection('air','air_heat')
    sim.link_thermal_buoyancy('air','air_heat',reference_k=300.)
    initial = sim.tracked_reactive_elements()
    initial_mass = sim.tracked_reactive_mass_kg()
    initial_energy = temp.energy_j
    before_cells = sorted([list(k) for k in sim._surface_areas('wood',link)])
    for _ in range(5):
        sim.step(.02)
    body.position[0] += .1  # controlled kinematic move for coupling demonstration
    after_cells = sorted([list(k) for k in sim._surface_areas('wood',link)])
    for _ in range(5):
        sim.step(.02)
    final = sim.tracked_reactive_elements()
    max_element_error = max(abs(final.get(k,0.) - initial.get(k,0.)) for k in set(initial)|set(final))
    report = {
        'model': 'cpu_reduced_order_surface_transport_v0.9',
        'elapsed_simulation_s': sim.world.time,
        'mapped_surface_cells_before': len(before_cells),
        'mapped_surface_cells_after_move': len(after_cells),
        'surface_mapping_changed_after_move': before_cells != after_cells,
        'net_oxygen_consumed_mol': sim.diagnostics.oxygen_consumed_from_field_mol,
        'surface_oxygen_uptake_mol': sim.diagnostics.surface_oxygen_uptake_mol,
        'co2_in_gas_field_mol': gas.total_moles('CO2'),
        'reactive_total_mass_error_kg': sim.tracked_reactive_mass_kg()-initial_mass,
        'reactive_element_max_error_mol': max_element_error,
        'reaction_heat_to_field_j': sim.diagnostics.reaction_heat_to_field_j,
        'heat_field_energy_before_j': initial_energy,
        'heat_field_energy_after_j': temp.energy_j,
        'gas_heat_advection_substeps': sim.diagnostics.gas_heat_advection_substeps,
        'thermal_buoyancy_max_vertical_velocity_m_s': sim.diagnostics.max_buoyancy_vertical_velocity_m_s,
        'max_mac_divergence_per_s': flow.max_divergence,
        'notice': 'Voxel face midpoint exchange; constant-capacity sensible heat advection + Boussinesq buoyancy; not compressible reacting CFD.',
    }
    (output/'report.json').write_text(json.dumps(report, indent=2),encoding='utf-8')
    sim.save(output/'world.json')
    return report
