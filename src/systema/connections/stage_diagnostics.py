"""Bounded and opt-in causal stage diagnostics for coupled physics.

This observes owner inventories and failure stages. It is NOT an assertion of
global world energy conservation, and it is NOT an automatic rollback engine.
"""
from __future__ import annotations
import math
import numpy as np


class CouplingStageError(RuntimeError):
    def __init__(self, stage, cause):
        self.stage=stage
        self.original_error=cause
        super().__init__(f'coupled stage {stage!r} failed: {type(cause).__name__}: {cause}')


def _finite_number(value, name):
    x=float(value)
    if not math.isfinite(x):
        raise FloatingPointError(f'nonfinite {name}')
    return x


def capture_stage_metrics(sim):
    """Report dimensional, separately owned amounts and flag invalid values.

    Do not sum unrelated thermal and chemical reference energies as if every
    owner had the same enthalpy zero. Finite checks are deliberate and cheap
    compared with a full serialized world checkpoint.
    """
    world=sim.world
    mass=0.
    attributes=('position','velocity','angular_velocity','orientation','force','torque')
    bodies=world.mechanics.bodies
    for key,body in bodies.items():
        mass+=_finite_number(body.mass,f'{key} mass')
    # One vectorized check per stage (per-attribute calls were ~40 % of an observer step);
    # the slow scan below only names the first offender, in the same order as before.
    if bodies and not np.isfinite(np.concatenate([getattr(b,a) for b in bodies.values() for a in attributes])).all():
        for key,body in bodies.items():
            for attribute in attributes:
                if not np.all(np.isfinite(getattr(body,attribute))):
                    raise FloatingPointError(f'nonfinite {key}.{attribute}')
    metrics=dict(world_time_s=_finite_number(world.time,'world time'),
                 body_count=len(world.mechanics.bodies),
                 rigid_mass_kg=_finite_number(mass,'rigid mass'),
                 kinetic_energy_j=_finite_number(world.mechanics.kinetic_energy(),'kinetic energy'),
                 thermal_node_energy_j=_finite_number(
                     sum(node.energy_j for node in sim.thermal.values()),'thermal energy'))
    metrics['external_load_work_j']=_finite_number(
        world.mechanics.external_load_work_j,'external load work')
    metrics['gravity_work_j']=_finite_number(
        world.mechanics.gravity_work_j,'gravity work')
    if world.mechanics.contact_dissipation_j or world.mechanics.contact_numerical_gain_j:
        metrics['contact_dissipation_j']=_finite_number(
            world.mechanics.contact_dissipation_j,'contact energy loss')
        metrics['contact_unresolved_gain_j']=_finite_number(
            world.mechanics.contact_numerical_gain_j,'contact numerical gain')
    if (world.mechanics.grasps or world.mechanics.grasp_damping_heat_j
        or world.mechanics.grasp_unresolved_release_energy_j):
        metrics['grasp_elastic_energy_j']=_finite_number(
            world.mechanics.grasp_potential_energy(),'grasp elastic energy')
        metrics['grasp_damping_reservoir_j']=_finite_number(
            world.mechanics.grasp_damping_heat_j,'grasp damping reservoir')
        metrics['grasp_unresolved_release_j']=_finite_number(
            world.mechanics.grasp_unresolved_release_energy_j,'grasp release energy')
    if sim.water is not None:
        if not np.isfinite(sim.water.depth).all() or np.min(sim.water.depth)<-1e-9:
            raise FloatingPointError('invalid surface water cells')
        metrics['surface_water_m3']=_finite_number(sim.water.volume_m3,'surface water')
    if sim.soil_water is not None:
        soil=sim.soil_water
        if (not np.isfinite(soil.water_m3).all() or
            (soil.water_m3< -1e-9).any() or
            (soil.water_m3>soil.capacity_m3+1e-9).any()):
            raise FloatingPointError('invalid soil water cells')
        metrics['soil_water_m3']=_finite_number(soil.stored_water_m3,'soil water')
        metrics['atmospheric_water_m3']=_finite_number(
            soil.atmospheric_water_m3,'atmospheric water')
    if world.terrain is not None and world.terrain.sediment_layer is not None:
        layer=world.terrain.sediment_layer
        metrics['sediment_mass_kg']=_finite_number(
            layer.total_mass_kg,'total mobile sediment')
        metrics['suspended_sediment_kg']=_finite_number(
            layer.suspended_mass_kg,'suspended sediment')
    if world.terrain is not None and world.terrain.snowpack is not None:
        metrics['snow_water_equivalent_m3']=_finite_number(
            world.terrain.snowpack.total_water_m3,'snow water equivalent')
        metrics['linked_snow_fusion_j']=_finite_number(
            world.terrain.snowpack.linked_thermal_melt_j,'snow fusion energy')
    if sim.local_plants is not None:
        metrics['plant_plus_atmospheric_carbon_kg']=_finite_number(
            sim.local_plants.total_carbon_kg,'plant carbon')
    if sim.acoustic_wavefields:
        metrics['acoustic_wave_energy_j']=_finite_number(
            sum(f.energy_j for f in sim.acoustic_wavefields.values()),'acoustic wave energy')
    if sim.maxwell_fields:
        metrics['maxwell_energy_j']=_finite_number(
            sum(f.energy_j for f in sim.maxwell_fields.values()),'Maxwell energy')
    if sim.physical_animals:
        metrics['animal_stored_energy_j']=_finite_number(
            sum(state.organism.stored_energy_j for state in sim.physical_animals.values()),
            'animal reserve energy')
    return metrics
