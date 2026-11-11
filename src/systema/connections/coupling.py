"""Multiphysics coordinator with explicit, documented state owners.
This is an executable CPU reference coupling, not implicit high-fidelity co-simulation.
"""
from __future__ import annotations
from dataclasses import dataclass
import math, json
from pathlib import Path
import numpy as np
from systema.w_world.world import World
from systema.units import positive, nonnegative
from systema.t_thermal.thermal import ThermalNode, PhaseWater
from systema.c_chemistry.chemistry import Reactor
from systema.f_fluids.fluids import SurfaceWater
from systema.e_electromagnetism.electromagnetism import DCCircuit
from systema.g_ecology.ecology import AnimalController
from systema.t_thermal.heat_field import HeatField3D
from systema.e_electromagnetism.electrostatic_field import ElectrostaticField3D
from systema.f_fluids.mac_fluid import IncompressibleMAC3D
from systema.c_chemistry.reactive_objects import ReactiveObject, GASEOUS
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.connections.surface_coupling import SurfaceExchangeLink
from systema.t_thermal.mixture_thermal import MixtureThermalLink
from systema.c_chemistry.reactive_sensible import ReactiveSensibleLink
from systema.g_ecology.ecohydrology import SoilWaterGrid, PlantPopulation
from systema.connections.stage_diagnostics import CouplingStageError, capture_stage_metrics
from systema.connections.transaction import TransactionFailure, closed_budgets, check_closed_budgets
from systema.f_fluids.water_cycle import HydrologicCycle
from systema.g_ecology.animal_physics import PhysicalAnimalState
from systema.g_ecology.grazing import GrazingLink
from systema.g_ecology.plant_colliders import PlantColliderLink, DRY_BIOMASS_CARBON_FRACTION
from systema.g_ecology.climate_boundary import RegionalClimateBoundary
from systema.t_thermal.snow_thermal import SnowThermalLink
from systema.o_optics.sunlight import SunlightBoundary
from systema.e_electromagnetism.maxwell import PeriodicMaxwell3D
from systema.a_acoustics.acoustic_wave import AcousticWaveField3D
from systema.a_acoustics.acoustic_sources import AcousticSourceLink
from systema.connections.coupling_terrain_water import TerrainWaterStages
from systema.connections.coupling_ecology import EcologyStages
from systema.connections.coupling_thermal import ThermalStages
from systema.connections.coupling_contacts import ContactStages
from systema.connections.coupling_chemistry import ChemistryStages
from systema.connections.coupling_fields import FieldStages
from systema.connections.coupling_chemistry import RetiredReactiveEnergy


@dataclass
class CouplingDiagnostics:
    mechanics_contacts:int=0
    chemical_events:int=0
    reaction_heat_j:float=0.
    conduction_heat_j:float=0.
    electro_joule_j:float=0.
    eroded_mass_kg:float=0.
    steps:int=0
    gas_moles_released:float=0.
    gas_transport_substeps:int=0
    oxygen_uptake_mol:float=0.
    oxygen_consumed_from_field_mol:float=0.
    reaction_heat_to_field_j:float=0.
    surface_exposed_area_m2:float=0.
    surface_oxygen_uptake_mol:float=0.
    gas_heat_advection_substeps:int=0
    max_buoyancy_vertical_velocity_m_s:float=0.
    mixture_thermal_substeps:int=0
    species_exchange_sensible_enthalpy_j:float=0.
    reactive_sensible_into_grid_j:float=0.
    reactive_sensible_from_grid_j:float=0.
    reactive_sensible_energy_residual_j:float=0.
    reference_reaction_conversion_error_j:float=0.
    phase_water_transfer_j:float=0.
    retired_gas_moles_released:float=0.
    retired_gas_sensible_to_field_j:float=0.
    retired_gas_reference_to_field_j:float=0.
    soil_infiltrated_m3:float=0.
    soil_diffusion_substeps:int=0
    sediment_entrained_kg:float=0.
    sediment_settled_kg:float=0.
    sediment_advected_kg:float=0.
    terrain_excavated_mass_kg:float=0.
    terrain_placed_mass_kg:float=0.
    terrain_excavation_work_j:float=0.
    terrain_contact_excavations:int=0
    snow_accumulated_m3:float=0.
    snow_melted_m3:float=0.
    snow_linked_thermal_melt_j:float=0.
    plant_carbon_assimilated_kg:float=0.
    plant_water_transpired_m3:float=0.
    atmosphere_rain_m3:float=0.
    surface_evaporation_m3:float=0.
    dietary_carbon_grazed_kg:float=0.
    dietary_carbon_respired_kg:float=0.
    acoustic_wave_source_events:int=0
    acoustic_wave_source_energy_j:float=0.


class CoupledSimulator(TerrainWaterStages, EcologyStages, ThermalStages, ContactStages, ChemistryStages, FieldStages):
    """All 8 named physics domains have interfaces. Body dynamics are World-owned.
    Thermal/Chemical composition owned by per-object parcels; currents via network;
    fluid depth by SurfaceWater; acoustics/optics are observation services.
    """
    def __init__(self,world:World):
        self.world=world
        self.reactor=Reactor()
        self.thermal:dict[str,ThermalNode]={}
        self.thermal_edges:list[tuple[str,str,float]]=[]
        self.contact_heat_fractions:dict[str,float]={}
        # One axis-aligned, finite 3D heat-cell volume per source body.
        # (field ID, world origin XYZ in m, share of measured contact loss)
        self.contact_grid_heat_links:dict[str,tuple[str,tuple[float,float,float],float]]={}
        self.grasp_heat_links:dict[str,tuple[str,str,float,float]]={}
        self.snow_heat_links:list[SnowThermalLink]=[]
        self.water:SurfaceWater|None=None
        self.soil_water:SoilWaterGrid|None=None
        self.local_plants:PlantPopulation|None=None
        self.plant_colliders:dict[str,PlantColliderLink]={}
        self.terrain_impact_params:dict|None=None
        self.hydrologic_cycle:HydrologicCycle|None=None
        self.regional_climate:RegionalClimateBoundary|None=None
        self.local_insolation=1.
        self.sunlight_boundary:SunlightBoundary|None=None
        self._plant_light_cache=None   # (time bucket, factors): see EcologyStages._plant_light_for_step
        self.circuit:DCCircuit|None=None
        self.circuit_heat_map:dict[int,str]={}
        self.water_origin_xy=(0.,0.)
        self.animal_controller=AnimalController()
        self.physical_animals:dict[str,PhysicalAnimalState]={}
        self.grazing_links:list[GrazingLink]=[]
        self.diagnostics=CouplingDiagnostics()
        self.ambient_k=293.15
        # Optional local 3D fields. They complement, rather than overwrite,
        # global reduced-order region and lumped-object solvers.
        self.heat_fields:dict[str,HeatField3D]={}
        self.electro_fields:dict[str,ElectrostaticField3D]={}
        self.maxwell_fields:dict[str,PeriodicMaxwell3D]={}
        self.acoustic_wavefields:dict[str,AcousticWaveField3D]={}
        self.acoustic_source_links:dict[str,AcousticSourceLink]={}
        self.fluid_fields:dict[str,IncompressibleMAC3D]={}
        self.heat_field_links:list[tuple[str,str,tuple[int,int,int],float]]=[]
        self.reactive_objects:dict[str,ReactiveObject]={}
        self.gas_fields:dict[str,GasSpeciesField3D]={}
        # (source body, MAC field, target cell, emitted gas species, per-step fraction)
        self.gas_source_links:list[tuple[str,str,tuple[int,int,int],tuple[str,...],float]]=[]
        # Optional oxygen uptake from a spatial cell (bounded mol/s transfer).
        self.oxygen_links:list[tuple[str,str,tuple[int,int,int],float]]=[]
        # Optional placement of a fraction of reaction heat into a 3D heat cell.
        self.reaction_heat_links:list[tuple[str,str,tuple[int,int,int],float]]=[]
        self.surface_exchange_links:list[SurfaceExchangeLink]=[]
        self.gas_heat_links:list[tuple[str,str]]=[]  # MAC flow id, aligned constant-capacity heat field id
        self.thermal_buoyancy_links:list[tuple[str,str,float,float]]=[]
        self.mixture_thermal_links:list[MixtureThermalLink]=[]
        self.reactive_sensible_links:list[ReactiveSensibleLink]=[]
        # Retired objects remain chemical owners but no longer have a rigid body
        # or thermal node. Keep their sensible energy and linked grid ownership.
        self.retired_reactive_energy:dict[str,RetiredReactiveEnergy]={}
        self.reference_energy_enabled=False
        self.phase_water:dict[str,PhaseWater]={}
        self.phase_water_links:list[tuple[str,str,float]]=[]  # body, water-id, conductance
        self._stage_trace_enabled=False
        self._stage_trace=[]
        self._stage_trace_limit=256
        self._stage_capture_replay=False
        self._stage_last_replay=None
        self._stage_last_failure=None
        self._approved_thermal_split=None  # ephemeral single-owner topology permit
        self._last_contact_window=None  # transient CPU observations, refreshed after a successful step
        self.world.register_topology_guard(self._guard_topology)
        self.world.register_geometry_edit_guard(self._guard_geometry_edit)

    def transactional_advance(self,seconds,dt=1/60,*,max_steps=50000,
                               mechanics_substeps=2,trace_entries=256,
                               native_contact_mode='reject',ballistic_ccd=False,before_step=None):
        """Run a FULL multi-step candidate atomically, without touching owner.

        before_step(candidate), if given, runs before every step: external loads are consumed by
        each step, so a controller that should act over the whole window re-applies them there.

        Unlike repeated transactional_step calls, the full snapshot is
        cloned once, saving O(N) serialize/deserialize overhead, while every
        accepted candidate substep checks all explicitly closed inventories
        and finite stage metrics. The caller ADOPTS the returned candidate;
        this never silently mutates the original simulator.
        """
        if isinstance(seconds,(bool,np.bool_)) or isinstance(dt,(bool,np.bool_)):
            raise ValueError('time and dt must be finite physical durations')
        total=float(seconds)
        preferred=float(dt)
        if (not math.isfinite(total) or total<=0 or
            not math.isfinite(preferred) or preferred<=0 or
            isinstance(max_steps,bool) or type(max_steps) is not int
            or max_steps<1 or max_steps>1_000_000 or
            isinstance(trace_entries,bool) or type(trace_entries) is not int
            or trace_entries<1):
            raise ValueError('invalid finite batch step horizon/budget')
        n=int(math.ceil(total/preferred))
        if n>max_steps:
            raise ValueError(f'batch requires {n} steps, over max_steps={max_steps}')
        native=self.world._native_runtime
        if native is not None and not getattr(native,'_default_chrono',False):
            raise RuntimeError('custom native runtime cannot be cloned for batch')
        baseline=self.to_dict()
        candidate=type(self).from_dict(baseline)
        candidate.enable_stage_trace(max_entries=trace_entries,capture_replay=False)
        h=total/n
        try:
            if native is not None:
                candidate.world.adopt_native_runtime(native)
            original_budgets=closed_budgets(candidate)
            for _ in range(n):
                if before_step is not None:
                    before_step(candidate)
                candidate.step(h,mechanics_substeps=mechanics_substeps,
                               native_contact_mode=native_contact_mode,
                               ballistic_ccd=ballistic_ccd)
                capture_stage_metrics(candidate)
                check_closed_budgets(original_budgets,closed_budgets(candidate))
        except Exception as exc:
            raise TransactionFailure(exc,candidate.stage_trace(),
                                     replay_snapshot=baseline) from exc
        return candidate

    def transactional_step(self, dt, mechanics_substeps=2, *,
                           trace_entries=256, native_contact_mode='reject',
                           ballistic_ccd=False):
        """Return a NEW committed candidate, leaving this simulator untouched.

        This is a copy-on-write CPU or default PyChrono integration step. Callers must
        explicitly use the returned simulator as the new owner; all external
        references to old bodies remain associated with the old world.
        Constructing the candidate also checks snapshot serialization and
        restoration. The original simulator is unchanged if a solver stage
        raises, a numeric value is invalid or an explicit closed inventory
        changes. This costs a complete snapshot and must be benchmarked for
        large 3D grids. The default Chrono runtime is SHARED with the candidate:
        its fingerprint matches the identical clone, so the engine (sleeping,
        contact history) continues; stepping the original again later rebuilds
        it from the original World state. Custom native factories are rejected.
        """
        original_native=self.world._native_runtime
        if original_native is not None and not getattr(original_native,'_default_chrono',False):
            raise RuntimeError('custom native runtime cannot be safely cloned')
        if (isinstance(trace_entries,bool) or not isinstance(trace_entries,int)
            or trace_entries<1):
            raise ValueError('trace_entries must be a positive integer')
        before=self.to_dict()
        candidate=type(self).from_dict(before)
        candidate.enable_stage_trace(max_entries=trace_entries,
                                     capture_replay=False)
        try:
            if original_native is not None:
                candidate.world.adopt_native_runtime(original_native)
            initial=closed_budgets(candidate)
            candidate.step(dt, mechanics_substeps=mechanics_substeps,
                           native_contact_mode=native_contact_mode,
                           ballistic_ccd=ballistic_ccd)
            capture_stage_metrics(candidate)
            check_closed_budgets(initial,closed_budgets(candidate))
        except Exception as exc:
            raise TransactionFailure(exc,candidate.stage_trace(),
                                     replay_snapshot=before) from exc
        return candidate

    def enable_stage_trace(self, *, max_entries=256, capture_replay=False):
        """Enable bounded stage-level diagnostics without changing physics.

        With capture_replay=True, preserve the snapshot at the start of the
        most recent attempted step (memory-intensive for large grids).
        Native runtime internal solver state cannot be replayed from JSON.
        """
        if isinstance(max_entries,bool) or not isinstance(max_entries,int) or max_entries<1:
            raise ValueError('max_entries must be a positive integer')
        self._stage_trace_enabled=True
        self._stage_trace_limit=max_entries
        self._stage_capture_replay=bool(capture_replay)
        self._stage_trace=[]
        self._stage_last_failure=None
        self._stage_last_replay=None

    def disable_stage_trace(self):
        self._stage_trace_enabled=False

    def stage_trace(self):
        """Copy the bounded stage records for inspection and serialization."""
        return [dict(item) for item in self._stage_trace]

    def export_stage_trace(self, path):
        """Persist the last trace and optional pre-step replay without side effects."""
        payload=dict(schema=1,trace=self.stage_trace(),
                     error=self._stage_last_failure,
                     replay_snapshot=self._stage_last_replay,
                     replay_caveat=('Native engine internal state is not serialized.'
                                    if self.world.mechanics_backend!='cpu' else None))
        output=Path(path)
        output.parent.mkdir(parents=True,exist_ok=True)
        tmp=output.with_suffix(output.suffix+'.tmp')
        tmp.write_text(json.dumps(payload,allow_nan=False,indent=2),encoding='utf-8')
        tmp.replace(output)
        return str(output)

    def _run_stage(self, name, fn, *args, **kwargs):
        if not self._stage_trace_enabled:
            return fn(*args,**kwargs)
        before=capture_stage_metrics(self)
        try:
            result=fn(*args,**kwargs)
            after=capture_stage_metrics(self)
        except Exception as exc:
            record=dict(step=self.diagnostics.steps,stage=name,ok=False,
                        before=before,exception_type=type(exc).__name__,
                        exception=str(exc))
            self._stage_trace.append(record)
            self._stage_trace=self._stage_trace[-self._stage_trace_limit:]
            self._stage_last_failure=record
            raise CouplingStageError(name,exc) from exc
        self._stage_trace.append(dict(step=self.diagnostics.steps,stage=name,
                                      ok=True,before=before,after=after))
        self._stage_trace=self._stage_trace[-self._stage_trace_limit:]
        return result

    def _guard_geometry_edit(self, body_id):
        if any(link.body_id==body_id for link in self.plant_colliders.values()):
            raise RuntimeError(
                'plant biomass owns the collider mass; direct wear requires '
                'a carbon-aware material transfer law')

    def _guard_topology(self,body_id):
        """Fail closed until coupled energy/material owners can be repartitioned.

        A World fracture removes the parent's physical ID; preserving conserved
        chemical/thermal state requires a separate transactional split protocol.
        """
        if self._approved_thermal_split==body_id:
            return  # explicit preflight and immediate child thermal ownership handoff
        coupled=(body_id in self.thermal or body_id in self.reactive_objects or
                 any(body_id in (a,b) for a,b,_ in self.thermal_edges) or
                 any(b==body_id for b,_,_,_ in self.heat_field_links) or
                 any(b==body_id for b,*_ in self.gas_source_links) or
                 any(b==body_id for b,*_ in self.oxygen_links) or
                 any(b==body_id for b,*_ in self.reaction_heat_links) or
                 any(link.body_id==body_id for link in self.surface_exchange_links) or
                 any(link.body_id==body_id for link in self.reactive_sensible_links) or
                 any(b==body_id for b,_,_ in self.phase_water_links) or
                 body_id in self.circuit_heat_map.values() or
                 any(link.body_id==body_id for link in self.plant_colliders.values()))
        if coupled:
            raise RuntimeError('topology change would orphan coupled energy/material owner; explicit transfer required')

    def step(self,dt,mechanics_substeps=2,*,native_contact_mode='reject',
             ballistic_ccd=False):
        """Explicit operator splitting. Small dt advised for strong coupling."""
        if isinstance(dt,(bool,np.bool_)):
            raise ValueError('dt must be a finite physical duration')
        dt=positive(dt,'dt')
        if (isinstance(mechanics_substeps,(bool,np.bool_)) or
            not isinstance(mechanics_substeps,(int,np.integer)) or mechanics_substeps<1):
            raise ValueError('mechanics_substeps must be a positive integer')
        if (not math.isfinite(self.world.time) or self.world.time<0 or
            not math.isfinite(self.world.time+dt)):
            raise ValueError('world clock would become invalid or overflow')
        if self._stage_trace_enabled:
            self._stage_last_failure=None
            self._stage_last_replay=(self.to_dict() if self._stage_capture_replay else None)
        native=self.world._native_runtime
        if self.grasp_heat_links and ballistic_ccd:
            raise RuntimeError('grasp heat requires CPU spring mechanics')
        heat_links=bool(self.contact_heat_fractions or self.contact_grid_heat_links)
        if heat_links and ballistic_ccd:
            raise RuntimeError('contact heat requires CPU discrete impulse-resolved mechanics')
        if native_contact_mode not in ('reject','observe_only'):
            raise ValueError('native_contact_mode must be reject or observe_only')
        # Contact consumers (sound, wear, heat, excavation, structure window) need CPU-meaning
        # Contact records: CPU mechanics or a native backend with per-substep records (K2-rec).
        consumers=native is None
        if native is not None:
            self._run_stage('native_preflight',native.synchronize,self.world)
            recorded=getattr(native.backend,'contact_records',None) is not None
            consumers=recorded and native_contact_mode!='observe_only'
            if not recorded and native_contact_mode!='observe_only':
                raise RuntimeError('native rigid backend has no calibrated per-contact impulse callback: coupled contact wear/sound is unsupported; use cpu')
            if heat_links and not consumers:
                raise RuntimeError('contact heat requires CPU discrete impulse-resolved mechanics')
            if not getattr(native.backend,'contact_reporting_available',False):
                raise RuntimeError('native contact observer is unavailable; coupled step rejected before field mutation')
        if ballistic_ccd:
            if native is not None:
                raise RuntimeError('ballistic CCD requires CPU mechanics')
            if (self.world.mechanics.terrain_sampler is not None
                or self.world.mechanics.voxel_shapes or self.world.mechanics.joints
                or self.physical_animals):
                raise RuntimeError('ballistic CCD needs jointless, unactuated spheres on flat ground')
            if any(np.any(b.force) or np.any(b.torque)
                   for b in self.world.mechanics.bodies.values()):
                raise RuntimeError('ballistic CCD cannot share an active external actuator')
        # Physical light speed requires nanosecond-scale EM substeps at metre
        # resolution. Reject impossible windows BEFORE modifying other owners.
        for field in self.maxwell_fields.values():
            field.required_substeps(dt)
        for field in self.acoustic_wavefields.values():
            field.required_substeps(dt)
        self._last_contact_window=None
        contact_window_start=self.world.time
        if self.regional_climate is not None:
            self._run_stage('regional_climate',self._regional_climate_step)
        self._run_stage('circuit',self._circuit_step,dt)
        self._run_stage('water_soil_plants',self._water_step,dt)
        self._run_stage('thermal_first',self._thermal_step,dt*.5)
        if self.snow_heat_links:
            self._run_stage('snow_heat_fusion',self._snow_heat_step,dt)
        self._run_stage('phase_first',self._phase_water_step,dt*.5)
        self._run_stage('fields',self._field_step,dt)
        if self.maxwell_fields:
            self._run_stage('maxwell',self._maxwell_step,dt)
        if self.acoustic_wavefields:
            self._run_stage('acoustic_wave',self._acoustic_wave_step,dt)
        self._run_stage('chemistry',self._chemical_step,dt)
        self._run_stage('gas_transport',self._gas_transport_step,dt)
        self._run_stage('gas_heat',self._gas_heat_step,dt)
        self._run_stage('buoyancy',self._buoyancy_step,dt)
        self._run_stage('phase_second',self._phase_water_step,dt*.5)
        self._run_stage('thermal_second',self._thermal_step,dt*.5)
        self._run_stage('fluid_forces',self._fluid_forces,dt)
        self._run_stage('electric_forces',self._charged_body_forces)
        self._run_stage('animal_motor',self._animal_force_step,dt)
        if ballistic_ccd:
            contacts=self._run_stage('ballistic_mechanics',
                self.world.step_mechanics,dt,substeps=mechanics_substeps,
                ballistic_ccd=True)
        else:
            contacts=self._run_stage('mechanics',self.world.step_mechanics,
                                     dt,substeps=mechanics_substeps)
        # Impacts create measurable pressure transients. Sound selection is a
        # reduced-order source model, not elastic modal vibration analysis.
        for contact in (contacts if consumers else ()):
            if contact.impulse>.02 and abs(contact.relative_speed)>.5:
                source=contact.point
                self.world.emit(source,120.+30.*min(contact.impulse,20.),min(.2,contact.impulse*.01),.035)
        if consumers:
            if self.grasp_heat_links:
                self._run_stage('grasp_heat',self._grasp_heat_step,dt)
            if self.contact_heat_fractions or self.contact_grid_heat_links:
                self._run_stage('contact_heat',self._contact_heat_step,contacts,dt)
            self._run_stage('contact_wear',self._contacts_to_wear,contacts)
            if self.terrain_impact_params is not None:
                self._run_stage('ground_excavation',self._terrain_contact_excavation,contacts)
            if self.physical_animals:
                self._run_stage('animal_physiology',self._animal_state_step,dt,contacts)
                if self.grazing_links:
                    self._run_stage('grazing',self._animal_grazing_step,dt)
        # Native mode observes real contact geometry/forces only.  Do not
        # fabricate impact impulse, sound amplitude or mechanical wear.
        observed = self.world.native_contact_observations() if native is not None else ()
        self.world.time+=dt
        self.diagnostics.mechanics_contacts+=len(contacts) if consumers else len(observed)
        self.diagnostics.steps+=1
        if consumers and not ballistic_ccd:
            poses={key:(body,body.position.copy(),body.orientation.copy(),body.geometry_revision)
                   for key,body in self.world.mechanics.bodies.items() if body.static}
            self._last_contact_window=(contact_window_start,self.world.time,contacts,poses,native)
        return self.diagnostics
    def to_dict(self):
        return dict(version=11,world=self.world.to_dict(),
                    soil_water=None if self.soil_water is None else self.soil_water.to_dict(),
                    hydrologic_cycle=None if self.hydrologic_cycle is None else self.hydrologic_cycle.to_dict(),
                    regional_climate=None if self.regional_climate is None else self.regional_climate.to_dict(),
                    local_insolation=self.local_insolation,
                    sunlight_boundary=(None if self.sunlight_boundary is None
                                       else self.sunlight_boundary.to_dict()),
                    plant_light_cache=(None if self._plant_light_cache is None else
                                       [self._plant_light_cache[0],dict(sorted(self._plant_light_cache[1].items()))]),
                    local_plants=None if self.local_plants is None else self.local_plants.to_dict(),
                    plant_colliders={key:link.to_dict() for key,link in self.plant_colliders.items()},
                    terrain_impact_params=self.terrain_impact_params,
                    physical_animals={key:value.to_dict() for key,value in self.physical_animals.items()},
                    grazing_links=[link.to_dict() for link in self.grazing_links],
            thermal={k:vars(v) for k,v in self.thermal.items()},
            thermal_edges=self.thermal_edges,
            contact_heat_fractions=dict(sorted(self.contact_heat_fractions.items())),
            contact_grid_heat_links=[[body,field,list(origin),fraction]
                for body,(field,origin,fraction) in sorted(self.contact_grid_heat_links.items())],
            grasp_heat_links=[[gid,a,b,fa,fb] for gid,(a,b,fa,fb)
                              in sorted(self.grasp_heat_links.items())],
            snow_heat_links=[l.to_dict() for l in self.snow_heat_links],
            water=None if self.water is None else dict(depth=self.water.depth.tolist(),terrain=self.water.terrain.tolist(),dx=self.water.dx,flow_coeff=self.water.flow_coeff),
            water_origin_xy=self.water_origin_xy,
            circuit=None if self.circuit is None else dict(resistors=[vars(x) for x in self.circuit.resistors],voltages=self.circuit.voltage_sources),
            circuit_heat_map={str(k):v for k,v in self.circuit_heat_map.items()},
            diagnostics=vars(self.diagnostics),ambient_k=self.ambient_k,
            heat_fields={k:v.to_dict() for k,v in self.heat_fields.items()},
            electro_fields={k:v.to_dict() for k,v in self.electro_fields.items()},
            maxwell_fields={k:v.to_dict() for k,v in self.maxwell_fields.items()},
            acoustic_wavefields={k:v.to_dict() for k,v in self.acoustic_wavefields.items()},
            acoustic_source_links={k:v.to_dict() for k,v in self.acoustic_source_links.items()},
            fluid_fields={k:v.to_dict() for k,v in self.fluid_fields.items()},
            heat_field_links=[[b,f,list(cell),g] for b,f,cell,g in self.heat_field_links],
            reactive_objects={k:v.to_dict() for k,v in self.reactive_objects.items()},
            gas_fields={k:v.to_dict() for k,v in self.gas_fields.items()},
            gas_source_links=[[body,field,list(cell),list(species),fraction]
                              for body,field,cell,species,fraction in self.gas_source_links],
            oxygen_links=[[body,field,list(cell),rate]
                          for body,field,cell,rate in self.oxygen_links],
            reaction_heat_links=[[body,field,list(cell),fraction]
                                 for body,field,cell,fraction in self.reaction_heat_links],
            surface_exchange_links=[link.to_dict() for link in self.surface_exchange_links],
            gas_heat_links=[list(link) for link in self.gas_heat_links],
            thermal_buoyancy_links=[list(link) for link in self.thermal_buoyancy_links],
            mixture_thermal_links=[link.to_dict() for link in self.mixture_thermal_links],
            reactive_sensible_links=[link.to_dict() for link in self.reactive_sensible_links],
            retired_reactive_energy={key:record.to_dict() for key,record in self.retired_reactive_energy.items()},
            reference_energy_enabled=self.reference_energy_enabled,
            phase_water={k:vars(v) for k,v in self.phase_water.items()},
            phase_water_links=[list(link) for link in self.phase_water_links])
    @classmethod
    def from_dict(cls,d):
        from systema.e_electromagnetism.electromagnetism import Resistor
        if d.get('version',1) not in (1,2,3,4,5,6,7,8,9,10,11):raise ValueError('unsupported coupled snapshot')
        x=cls(World.from_dict(d['world']))
        x.physical_animals={key:PhysicalAnimalState.from_dict(value)
                             for key,value in d.get('physical_animals',{}).items()}
        for key,motor in x.physical_animals.items():
            if (motor.animal_id!=key or motor.body_id not in x.world.mechanics.bodies
                or key not in x.world.animals):
                raise ValueError('physical animal snapshot references missing identity')
        x.thermal={k:ThermalNode(**v) for k,v in d.get('thermal',{}).items()}
        x.thermal_edges=[tuple(e) for e in d.get('thermal_edges',[])]
        for body,fraction in d.get('contact_heat_fractions',{}).items():
            x.register_contact_heat(body,fraction)
        for gid,a,b,fa,fb in d.get('grasp_heat_links',[]):
            if not isinstance(gid,str) or not gid or gid in x.grasp_heat_links:
                raise ValueError('invalid snapshot grasp heat identity')
            active=next((g for g in x.world.mechanics.grasps if g.id==gid),None)
            if active is not None and (a,b)!=(active.a,active.b):
                raise ValueError('grasp heat link conflicts with physical grasp')
            for body,share in ((a,fa),(b,fb)):
                if (body not in x.world.mechanics.bodies or
                    isinstance(share,(bool,np.bool_)) or
                    not isinstance(share,(float,int)) or
                    not math.isfinite(share) or share<0 or share>1 or
                    (share>0 and body not in x.thermal)):
                    raise ValueError('invalid snapshot grasp heat allocation')
            if not 0<fa+fb<=1:
                raise ValueError('invalid snapshot grasp heat shares')
            x.grasp_heat_links[gid]=(a,b,float(fa),float(fb))
        if d.get('water') is not None:x.water=SurfaceWater(**d['water'])
        if (x.world.terrain is not None and
            (x.world.terrain.sediment_layer is not None or
             x.world.terrain.snowpack is not None)):
            if x.water is None:
                raise ValueError('mobile sediment snapshot has no surface-water owner')
            origin=np.asarray(d.get('water_origin_xy',(0,0)),dtype=float)
            for layer in (x.world.terrain.sediment_layer,x.world.terrain.snowpack):
                if layer is None:
                    continue
                stock_shape=(layer.bed_m3.shape if hasattr(layer,'bed_m3')
                             else layer.swe_m3.shape)
                if (stock_shape!=x.water.depth.shape
                    or not math.isclose(layer.dx,x.water.dx,rel_tol=1e-12)
                    or origin.shape!=(2,) or not np.allclose(layer.origin_xy,origin,
                                                              rtol=0.,atol=1e-12)):
                    raise ValueError('mobile sediment and surface-water bed mismatch')
            if not np.allclose(x.water.terrain,
                x.world.terrain.grid(origin,x.water.depth.shape,x.water.dx),
                rtol=0.,atol=1e-9):
                raise ValueError('mobile sediment and surface-water bed mismatch')
        x.water_origin_xy=tuple(d.get('water_origin_xy',(0,0)))
        for item in d.get('snow_heat_links',[]):
            try:
                link=SnowThermalLink.from_dict(item)
                x.link_snow_thermal_melt(link.body_id,link.cell,
                    conductance_w_k=link.conductance_w_k,reach_m=link.reach_m)
            except (RuntimeError,ValueError,TypeError) as error:
                raise ValueError('invalid snapshot snow thermal link') from error
        if d.get('hydrologic_cycle') is not None:
            x.hydrologic_cycle=HydrologicCycle.from_dict(d['hydrologic_cycle'])
        if d.get('soil_water') is not None:
            x.soil_water=SoilWaterGrid.from_dict(d['soil_water'])
            x.soil_water._check_surface(x.water)
            if x.world.terrain is None:
                raise ValueError('soil water requires a persisted terrain')
        if x.hydrologic_cycle is not None and (x.soil_water is None or x.water is None):
            raise ValueError('hydrologic cycle snapshot missing owned water reservoirs')
        if d.get('local_plants') is not None:
            if x.soil_water is None:
                raise ValueError('plant owner requires soil water')
            x.local_plants=PlantPopulation.from_dict(d['local_plants'])
            for plant in x.local_plants.plants.values():
                if any(c>=x.soil_water.water_m3.shape[i] for i,c in enumerate(plant.cell)):
                    raise ValueError('plant snapshot position outside soil grid')
        x.plant_colliders={key:PlantColliderLink.from_dict(item)
                           for key,item in d.get('plant_colliders',{}).items()}
        for key,link in x.plant_colliders.items():
            if (link.plant_id!=key or x.local_plants is None
                or key not in x.local_plants.plants
                or link.body_id not in x.world.mechanics.bodies
                or link.body_id not in x.world.geometry
                or not x.world.mechanics.bodies[link.body_id].static):
                raise ValueError('plant collider snapshot references invalid physical owner')
            body=x.world.mechanics.bodies[link.body_id]
            stock=x.local_plants.plants[key].carbon_kg
            if (stock<=0 or not math.isclose(body.mass,
                stock/DRY_BIOMASS_CARBON_FRACTION,rel_tol=1e-9,abs_tol=1e-9)):
                raise ValueError('plant collider mass and carbon inventory disagree')
        x.grazing_links=[GrazingLink.from_dict(link) for link in d.get('grazing_links',[])]
        for link in x.grazing_links:
            if (x.local_plants is None or link.animal_id not in x.physical_animals
                or link.plant_id not in x.local_plants.plants):
                raise ValueError('snapshot grazing link has missing animal or plant')
        if d.get('circuit') is not None:
            x.circuit=DCCircuit()
            for k,v in d['circuit']['voltages'].items():x.circuit.fix_voltage(k,v)
            for rr in d['circuit']['resistors']:x.circuit.add_resistor(rr['a'],rr['b'],rr['ohms'])
        x.circuit_heat_map={int(k):v for k,v in d.get('circuit_heat_map',{}).items()}
        x.diagnostics=CouplingDiagnostics(**d.get('diagnostics',{}))
        x.ambient_k=d.get('ambient_k',293.15)
        if d.get('terrain_impact_params') is not None:
            x.enable_terrain_impact_excavation(**d['terrain_impact_params'])
        x.local_insolation=float(d.get('local_insolation',1.))
        if d.get('sunlight_boundary') is not None:
            if x.local_plants is None:
                raise ValueError('snapshot sunlight requires individual plants')
            x.sunlight_boundary=SunlightBoundary.from_dict(d['sunlight_boundary'])
        cache=d.get('plant_light_cache')
        if cache is not None:
            bucket,factors=int(cache[0]),{str(k):float(v) for k,v in cache[1].items()}
            if not all(math.isfinite(v) and 0<=v<=1 for v in factors.values()):
                raise ValueError('invalid cached plant light factors')
            x._plant_light_cache=(bucket,factors)
        if not math.isfinite(x.local_insolation) or x.local_insolation<0:
            raise ValueError('invalid local climate insolation')
        if d.get('regional_climate') is not None:
            if x.hydrologic_cycle is None or x.local_plants is None:
                raise ValueError('regional climate snapshot requires finite water and plant owners')
            x.regional_climate=RegionalClimateBoundary.from_dict(d['regional_climate'])
        x.heat_fields={k:HeatField3D.from_dict(v) for k,v in d.get('heat_fields',{}).items()}
        for body,field,origin,fraction in d.get('contact_grid_heat_links',[]):
            x.register_contact_grid_heat(body,field,origin,fraction)
        x.electro_fields={k:ElectrostaticField3D.from_dict(v) for k,v in d.get('electro_fields',{}).items()}
        x.maxwell_fields={k:PeriodicMaxwell3D.from_dict(v) for k,v in d.get('maxwell_fields',{}).items()}
        x.acoustic_wavefields={k:AcousticWaveField3D.from_dict(v) for k,v in d.get('acoustic_wavefields',{}).items()}
        x.acoustic_source_links={k:AcousticSourceLink.from_dict(v)
                                 for k,v in d.get('acoustic_source_links',{}).items()}
        for key,link in x.acoustic_source_links.items():
            if (key!=link.field_id or key not in x.acoustic_wavefields
                or link.event_cursor>len(x.world.acoustics.events)):
                raise ValueError('snapshot acoustic source link references an invalid field or event cursor')
        x.fluid_fields={k:IncompressibleMAC3D.from_dict(v) for k,v in d.get('fluid_fields',{}).items()}
        x.heat_field_links=[(b,f,tuple(cell),g) for b,f,cell,g in d.get('heat_field_links',[])]
        x.reactive_objects={k:ReactiveObject.from_dict(v) for k,v in d.get('reactive_objects',{}).items()}
        x.gas_fields={k:GasSpeciesField3D.from_dict(v) for k,v in d.get('gas_fields',{}).items()}
        x.gas_source_links=[(body,fluid,tuple(cell),tuple(species),float(fraction))
                            for body,fluid,cell,species,fraction in d.get('gas_source_links',[])]
        for fluid_id,field in x.gas_fields.items():
            if fluid_id not in x.fluid_fields or field.shape!=x.fluid_fields[fluid_id].shape or not math.isclose(field.dx,x.fluid_fields[fluid_id].dx,rel_tol=1e-12):
                raise ValueError('gas field without compatible flow')
        for body,fluid,cell,species,fraction in x.gas_source_links:
            if body not in x.reactive_objects or fluid not in x.gas_fields:
                raise ValueError('snapshot gas link has missing source or target')
            x.gas_fields[fluid]._valid_cell(cell)
            if not 0<=fraction<=1 or not species or any(name not in GASEOUS for name in species):
                raise ValueError('invalid snapshot gas link')
        for body,fluid,cell,rate in d.get('oxygen_links',[]):
            x.link_reactive_oxygen(body,fluid,cell,rate)
        for body,field,cell,fraction in d.get('reaction_heat_links',[]):
            x.link_reaction_heat(body,field,cell,fraction)
        for link in d.get('surface_exchange_links',[]):
            x.link_surface_exchange(**link)
        for flow,heat in d.get('gas_heat_links',[]):
            x.link_gas_heat_advection(flow,heat)
        for flow,heat,reference,beta in d.get('thermal_buoyancy_links',[]):
            x.link_thermal_buoyancy(flow,heat,reference,beta)
        for link in d.get('mixture_thermal_links',[]):
            x.link_mixture_thermal_transport(**link)
        for link in d.get('reactive_sensible_links',[]):
            x.link_reactive_sensible_energy(link['body_id'],link['flow_id'])
            if x.reactive_sensible_links[-1].heat_field_id != link['heat_field_id']:
                raise ValueError('reactive sensible snapshot heat field mismatch')
        for water_id,water_data in d.get('phase_water',{}).items():
            x.register_phase_water(water_id,PhaseWater(**water_data))
        for body,water_id,g in d.get('phase_water_links',[]):
            x.link_phase_water(body,water_id,g)
        # Validate retired owners before restoring the opt-in reference ledger.
        active_bodies={link.body_id for link in x.reactive_sensible_links}
        retained_water={wid for _,wid,_ in x.phase_water_links}
        for body,data in d.get('retired_reactive_energy',{}).items():
            if (body not in x.reactive_objects or body in x.world.mechanics.bodies
                or body in active_bodies or not isinstance(data,dict)):
                raise ValueError('invalid retired reactive body in snapshot')
            flow=data.get('flow_id')
            heat=data.get('heat_field_id')
            energy=float(data.get('sensible_j',float('nan')))
            water_ids=tuple(data.get('phase_water_ids',()))
            temperature=data.get('temperature_k')
            if temperature is not None:
                temperature=float(temperature)
            if (flow not in x.gas_fields or heat not in x.heat_fields
                or not any(link.flow_id==flow and link.heat_field_id==heat
                           for link in x.mixture_thermal_links)
                or not math.isfinite(energy) or energy < 0
                or (temperature is not None and (not math.isfinite(temperature) or temperature <= 0))
                or len(set(water_ids))!=len(water_ids)
                or any(wid not in x.phase_water or wid in retained_water for wid in water_ids)):
                raise ValueError('invalid retired reactive energy ledger in snapshot')
            retained_water.update(water_ids)
            x.retired_reactive_energy[body]=RetiredReactiveEnergy(flow,heat,energy,water_ids,temperature_k=temperature)
        if d.get('reference_energy_enabled',False):
            x.enable_reactive_reference_energy()
        return x
    def save(self,path):
        p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
        tmp=p.with_suffix(p.suffix+'.tmp')
        tmp.write_text(json.dumps(self.to_dict(),separators=(',',':')),encoding='utf-8')
        tmp.replace(p)
        return p
    @classmethod
    def load(cls,path):return cls.from_dict(json.loads(Path(path).read_text(encoding='utf-8')))
    def advance(self,seconds,dt=1/60,*,native_contact_mode='reject'):
        if isinstance(seconds,(bool,np.bool_)) or isinstance(dt,(bool,np.bool_)):
            raise ValueError('time and dt must be finite physical durations')
        seconds=nonnegative(seconds,'seconds');dt=positive(dt,'dt')
        if (not math.isfinite(self.world.time) or self.world.time<0 or
            not math.isfinite(self.world.time+seconds)):
            raise ValueError('world clock would become invalid or overflow')
        if seconds/dt>2_000_000:raise ValueError('requires explicit HPC / time-acceleration plan')
        n=int(math.ceil(seconds/dt))
        for _ in range(n):self.step(seconds/n,native_contact_mode=native_contact_mode)
        return self.diagnostics
