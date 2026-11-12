"""Small, honest integration demonstration of newly assembled v0.2 modules."""
from __future__ import annotations
from pathlib import Path
import json
import numpy as np
from systema.w_world.world import World,DAY
from systema.k_mechanics.mechanics import Body
from systema.m_matter.geometry import VoxelSolid
from systema.connections.coupling import CoupledSimulator
from systema.c_chemistry.chemistry import Mixture
from systema.c_chemistry.reactive_objects import ReactiveObject
from systema.w_world.disturbances import Disturbance
from systema.t_thermal.heat_field import HeatField3D
from systema.e_electromagnetism.electrostatic_field import ElectrostaticField3D
from systema.f_fluids.mac_fluid import IncompressibleMAC3D


def run(out='output/advanced_demo'):
    output=Path(out);output.mkdir(parents=True,exist_ok=True)
    w=World(123)
    g=VoxelSolid.block([.2,.2,.2],.02,'wood')
    w.add_body(Body('wood_block',position=[2.,2.,1.],material='wood',radius=.2),solid=g)
    sim=CoupledSimulator(w)
    sim.register_thermal('wood_block')
    # Keep the chemistry parcel's condensed mass separate from surrounding gas.
    parcel=ReactiveObject(Mixture({'WOOD':10.}),Mixture())
    sim.attach_reactive_object('wood_block',parcel)
    sim.thermal['wood_block'].temp_k=850.
    sim.ambient_k=850.
    field=HeatField3D(np.full((3,3,3),300.),np.full((3,3,3),500.),
                      np.full((3,3,3),800.),np.full((3,3,3),.8),.05)
    sim.heat_fields['local_heat']=field
    sim.link_heat_field('wood_block','local_heat',(1,1,1),2.)
    sim.link_reaction_heat('wood_block','local_heat',(1,1,1),fraction=.4)
    flow=IncompressibleMAC3D((3,3,3),.1,density=1.2)
    flow.u[1,1,1]=.5
    sim.fluid_fields['local_air']=flow
    local_gas=sim.register_gas_field('local_air',diffusion_m2_s=1e-4)
    # Representative finite oxygen stock: 9 mol/m3 in the closed MAC box.
    for cell in np.ndindex(flow.shape):
        local_gas.deposit('O2',cell,9.*local_gas.cell_volume_m3)
    initial_oxygen_mol=local_gas.total_moles('O2')
    sim.link_reactive_oxygen('wood_block','local_air',(1,1,1),max_moles_per_s=.5)
    sim.link_reactive_gas('wood_block','local_air',(1,1,1))
    eps=np.ones((3,3,3))*8.854e-12
    electrodes=np.zeros((3,3,3),bool);electrodes[0]=True;electrodes[-1]=True
    volt=np.zeros_like(eps);volt[-1]=5
    sim.electro_fields['electrostatic']=ElectrostaticField3D(eps,np.zeros_like(eps),electrodes,volt,.1)
    total_mass_before=sim.tracked_reactive_mass_kg()
    start_grid_energy=field.energy_j
    for _ in range(10):sim.step(.005)
    potential=sim.electro_fields['electrostatic'].solve()
    report=dict(model='cpu_reduced_order_advanced_v0.8',sim_time_s=sim.world.time,
                chemical_total_mass_kg=sim.tracked_reactive_mass_kg(),
                chemical_start_mass_kg=total_mass_before,
                chemically_conserved_mass=bool(np.isclose(sim.tracked_reactive_mass_kg(),total_mass_before,rtol=1e-8)),
                gas_co2_mol=sim.gas_fields['local_air'].total_moles('CO2'),
                gas_h2o_mol=sim.gas_fields['local_air'].total_moles('H2O'),
                spatial_oxygen_initial_mol=initial_oxygen_mol,
                spatial_oxygen_final_mol=sim.gas_fields['local_air'].total_moles('O2'),
                oxygen_consumed_from_field_mol=sim.diagnostics.oxygen_consumed_from_field_mol,
                reaction_heat_to_field_j=sim.diagnostics.reaction_heat_to_field_j,
                structural_mass_kg=sim.world.mechanics.bodies['wood_block'].mass,
                remaining_voxel_count=g.occupied,
                local_heat_energy_j=field.energy_j,
                local_heat_initial_energy_j=start_grid_energy,
                local_fluid_max_divergence_per_s=flow.max_divergence,
                electrostatic_potential_centerline_v=potential[:,1,1].tolist(),
                tested_domains=['rigid-body','voxel reactive mass','heat 3D','fluid projection 3D','electrostatics 3D','3D reaction gas transport','spatial oxygen uptake','localized reaction heat'])
    sim.save(output/'coupled_sim.json')
    # Long-time region catch-up is demonstrated on a separate background-only
    # world because the active mechanics world must not silently skip steps.
    bw=World(123)
    scheduled=bw.schedule_disturbance(Disturbance(2,2,1,'fire',128.,256.,.4))
    bw.advance_calendar(3650)
    region=bw.get_region(2,2)
    report['regional_events_scheduled']=scheduled
    report['regional_last_day']=region.last_day
    report['regional_fire_damage']=region.fire_damage
    bw.save(output/'background_world.json')
    (output/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    return report
