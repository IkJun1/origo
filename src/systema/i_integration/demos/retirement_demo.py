"""v0.13: a consumed solid retains its gas and thermochemical energy owners.

This intentionally uses a toy chemical trace below the model's structural
cutoff to exercise topology removal; it is NOT a calibrated burning rate.
"""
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


def run(out='output/retirement_demo'):
    destination=Path(out)
    destination.mkdir(parents=True,exist_ok=True)
    world=World(1313)
    world.mechanics.gravity[:]=0.
    world.mechanics.ground_z=-100.
    world.add_body(Body('fuel',[2.,2.,2.],material='wood'),
                   VoxelSolid.block((.2,.2,.2),.1,'wood'))
    sim=CoupledSimulator(world)
    node=sim.register_thermal('fuel')
    node.temp_k=295.
    node.area=0.
    node.emissivity=0.
    sim.attach_reactive_object('fuel',ReactiveObject(
        Mixture({'WOOD':1.e-12}),Mixture({'N2':.25})))
    shape=(5,5,5)
    sim.fluid_fields['air']=IncompressibleMAC3D(shape,.1,density=1.2)
    sim.register_gas_field('air',diffusion_m2_s=0.)
    sim.heat_fields['heat']=HeatField3D(np.full(shape,300.),np.ones(shape),
                                          np.full(shape,80.),np.full(shape,1e-12),.1)
    sim.link_surface_exchange('fuel','air',(1.75,1.75,1.75),0.,
                              heat_field_id='heat',heat_fraction=0.)
    sim.link_mixture_thermal_transport('air','heat',80.)
    sim.link_reactive_sensible_energy('fuel','air')
    sim.enable_reactive_reference_energy()
    sim.register_phase_water('ice',PhaseWater(.04,0.))
    sim.link_phase_water('fuel','ice',200.)
    energy_before=sim.tracked_reactive_thermochemical_energy_j()
    mass_before=sim.tracked_reactive_mass_kg()
    elements_before=sim.tracked_reactive_elements()
    sim.step(.01)
    energy_after=sim.tracked_reactive_thermochemical_energy_j()
    mass_after=sim.tracked_reactive_mass_kg()
    element_delta=max(abs(sim.tracked_reactive_elements().get(k,0.)-v)
                      for k,v in elements_before.items())
    if 'fuel' in sim.world.mechanics.bodies:
        raise RuntimeError('expected structural body to retire')
    if sim.phase_water_links:
        raise RuntimeError('retired body retained dangling phase-water link')
    sim.save(destination/'world.json')
    loaded=CoupledSimulator.load(destination/'world.json')
    for _ in range(3):
        sim.step(.01)
        loaded.step(.01)
    resume_delta=loaded.tracked_reactive_thermochemical_energy_j()-sim.tracked_reactive_thermochemical_energy_j()
    budget=loaded.reactive_energy_breakdown()
    report=dict(version='0.13.0',scenario='retired_reactive_energy_owner',
                initial_energy_j=energy_before,
                energy_after_retirement_j=energy_after,
                retirement_energy_residual_j=energy_after-energy_before,
                mass_balance_error_kg=mass_after-mass_before,
                max_element_error_mol=element_delta,
                restart_energy_error_j=resume_delta,
                retired_body_ids=budget['retired_body_ids'],
                retained_fusion_ids=budget['tracked_fusion_ids'],
                complete_ledger_j=budget['total_j'],
                ledger=budget,
                notice=('Only the closed opt-in reacting parcel / MAC grid / fusion water owners '
                        'are included. Depleted chemistry remains inert until explicitly relinked. '
                        'Ambient exchange, pressure work and full material phase transformations '
                        'are not included.'))
    (destination/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    return report
