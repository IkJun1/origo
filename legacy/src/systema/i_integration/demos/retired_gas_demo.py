"""v0.14: transfer gas from a retired reactive body to a spatial MAC cell.

Reduced-order material/enthalpy ownership experiment, not a resolved
post-combustion plume or an automatic location estimator.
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
from systema.w_world.world import World


def run(out='output/retired_gas_demo'):
    dest=Path(out)
    dest.mkdir(parents=True,exist_ok=True)
    world=World(1414)
    world.mechanics.gravity[:]=0.
    world.mechanics.ground_z=-100.
    world.add_body(Body('fuel',[2.,2.,2.],material='wood'),
                   VoxelSolid.block((.2,.2,.2),.1,'wood'))
    sim=CoupledSimulator(world)
    node=sim.register_thermal('fuel')
    node.temp_k=325.
    node.area=0.
    node.emissivity=0.
    sim.attach_reactive_object('fuel',ReactiveObject(
        Mixture({'WOOD':1.e-12}),Mixture({'N2':.18,'CO2':.06,'H2O':.04})))
    shape=(4,4,4)
    sim.fluid_fields['air']=IncompressibleMAC3D(shape,.1,density=1.2)
    sim.register_gas_field('air',diffusion_m2_s=0.)
    sim.heat_fields['heat']=HeatField3D(np.full(shape,300.),
        np.full(shape,1.2),np.full(shape,80.),np.full(shape,1.e-12),.1)
    sim.link_surface_exchange('fuel','air',(1.85,1.85,1.85),0.,
        release_rate_per_s=0.,heat_field_id='heat')
    sim.link_mixture_thermal_transport('air','heat',80.)
    sim.link_reactive_sensible_energy('fuel','air')
    sim.enable_reactive_reference_energy()
    sim.step(.001)
    if 'fuel' not in sim.retired_reactive_energy:
        raise RuntimeError('expected a retired reactive owner')
    initial_mass=sim.tracked_reactive_mass_kg()
    initial_elements=sim.tracked_reactive_elements()
    initial_energy=sim.tracked_reactive_thermochemical_energy_j()
    partial=sim.release_retired_gas('fuel',(1,1,1),('CO2',),fraction=.5)
    remaining=sim.release_retired_gas('fuel',(2,1,1))
    mass_error=sim.tracked_reactive_mass_kg()-initial_mass
    energy_error=sim.tracked_reactive_thermochemical_energy_j()-initial_energy
    atoms=sim.tracked_reactive_elements()
    element_error=max(abs(atoms.get(k,0.)-initial_elements.get(k,0.))
                      for k in set(atoms)|set(initial_elements))
    snap=dest/'world.json'
    sim.save(snap)
    restored=CoupledSimulator.load(snap)
    restart_error=(restored.tracked_reactive_thermochemical_energy_j()
                   -sim.tracked_reactive_thermochemical_energy_j())
    report=dict(version='0.14.0', model='explicit_retired_gas_ownership_transfer',
        retired_body='fuel', first_transfer=partial, second_transfer=remaining,
        initial_mass_kg=initial_mass, final_mass_kg=sim.tracked_reactive_mass_kg(),
        mass_error_kg=mass_error, max_element_error_mol=element_error,
        closed_subsystem_energy_error_j=energy_error,
        restart_energy_error_j=restart_error,
        total_moles_released=sim.diagnostics.retired_gas_moles_released,
        field_co2_mol=sim.gas_fields['air'].total_moles('CO2'),
        final_ledger=sim.reactive_energy_breakdown(),
        note=('Caller specifies finite destination cell; retained parcel is inert. '
              'Reference chemical energies are fitted, not experimental. '
              'No pressure feedback, open-boundary plumes or universal phase changes.'))
    (dest/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return report
