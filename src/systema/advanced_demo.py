"""Small, honest integration demonstration of newly assembled v0.2 modules."""
from __future__ import annotations
from pathlib import Path
import json
import numpy as np
from .world import World,DAY
from .mechanics import Body
from .geometry import VoxelSolid
from .coupling import CoupledSimulator
from .chemistry import Mixture
from .reactive_objects import ReactiveObject
from .disturbances import Disturbance
from .field_solvers import HeatField3D,ElectrostaticField3D,IncompressibleMAC3D


def run(out='output/advanced_demo'):
    output=Path(out);output.mkdir(parents=True,exist_ok=True)
    w=World(123)
    g=VoxelSolid.block([.2,.2,.2],.02,'wood')
    w.add_body(Body('wood_block',position=[2.,2.,1.],material='wood',radius=.2),solid=g)
    sim=CoupledSimulator(w)
    sim.register_thermal('wood_block')
    # Keep the chemistry parcel's condensed mass separate from surrounding gas.
    parcel=ReactiveObject(Mixture({'WOOD':10.}),Mixture({'O2':60.}))
    sim.attach_reactive_object('wood_block',parcel)
    sim.thermal['wood_block'].temp_k=850.
    sim.ambient_k=850.
    field=HeatField3D(np.full((3,3,3),300.),np.full((3,3,3),500.),
                      np.full((3,3,3),800.),np.full((3,3,3),.8),.05)
    sim.heat_fields['local_heat']=field
    sim.link_heat_field('wood_block','local_heat',(1,1,1),2.)
    flow=IncompressibleMAC3D((3,3,3),.1)
    flow.u[1,1,1]=.5
    sim.fluid_fields['local_water']=flow
    eps=np.ones((3,3,3))*8.854e-12
    electrodes=np.zeros((3,3,3),bool);electrodes[0]=True;electrodes[-1]=True
    volt=np.zeros_like(eps);volt[-1]=5
    sim.electro_fields['electrostatic']=ElectrostaticField3D(eps,np.zeros_like(eps),electrodes,volt,.1)
    total_mass_before=parcel.total_mass()
    start_grid_energy=field.energy_j
    for _ in range(10):sim.step(.005)
    potential=sim.electro_fields['electrostatic'].solve()
    report=dict(model='cpu_reduced_order_advanced_v0.2',sim_time_s=sim.world.time,
                chemical_total_mass_kg=parcel.total_mass(),
                chemical_start_mass_kg=total_mass_before,
                chemically_conserved_mass=bool(np.isclose(parcel.total_mass(),total_mass_before,rtol=1e-8)),
                structural_mass_kg=sim.world.mechanics.bodies['wood_block'].mass,
                remaining_voxel_count=g.occupied,
                local_heat_energy_j=field.energy_j,
                local_heat_initial_energy_j=start_grid_energy,
                local_fluid_max_divergence_per_s=flow.max_divergence,
                electrostatic_potential_centerline_v=potential[:,1,1].tolist(),
                tested_domains=['rigid-body','voxel reactive mass','heat 3D','fluid projection 3D','electrostatics 3D'])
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
