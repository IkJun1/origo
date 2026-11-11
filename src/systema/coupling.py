"""Multiphysics coordinator with explicit, documented state owners.
This is an executable CPU reference coupling, not implicit high-fidelity co-simulation.
"""
from __future__ import annotations
from dataclasses import dataclass,field,replace
import math,json
from pathlib import Path
import numpy as np
from .world import World
from .units import positive, nonnegative
from .thermal import ThermalNode,PhaseWater,conduct,radiate,convection
from .chemistry import Mixture,Reactor
from .fluids import SurfaceWater
from .electromagnetism import DCCircuit
from .materials import get_material
from .ecology import AnimalController
from .field_solvers import HeatField3D, ElectrostaticField3D, IncompressibleMAC3D
from .reactive_objects import ReactiveObject, GASEOUS
from .gas_transport import GasSpeciesField3D
from .voxel_contacts import rotation_matrix, voxel_displaced_volume
from .surface_coupling import SurfaceExchangeLink, exposed_face_area_by_cell, release_fraction
from .mixture_thermal import MixtureThermalLink, MOLAR_CV_J_MOL_K, mixture_capacity_density, transport_mixture_heat
from .reactive_sensible import ReactiveSensibleLink, parcel_capacity_j_k, transfer_gas_sensible
from .energy_reference import (CHEMICAL_POTENTIAL_J_MOL, chemical_energy_parcel, chemical_energy_gas_field,
                               validate_reference_reactions)
from .phase_exchange import exchange_phase_water
from .ecohydrology import SoilWaterGrid, IndividualPlant, PlantPopulation
from .stage_diagnostics import CouplingStageError, capture_stage_metrics
from .transaction import TransactionFailure, closed_budgets, check_closed_budgets
from .water_cycle import HydrologicCycle
from .animal_physics import PhysicalAnimalState, SPECIES_BODY
from .grazing import GrazingLink
from .plant_colliders import (PlantColliderLink, build_plant_solid,
                              DRY_BIOMASS_CARBON_FRACTION)
from .climate_boundary import RegionalClimateBoundary
from .sediment import TerrainSedimentLayer
from .snowpack import Snowpack2D
from .snow_thermal import SnowThermalLink, MELT_J_PER_M3, FUSION_K
from .sunlight import SunlightBoundary, light_factors
from .maxwell import PeriodicMaxwell3D
from .acoustic_wave import AcousticWaveField3D
from .acoustic_sources import AcousticSourceLink
from .biophysics import Organism
from .mechanics import Body
from .ecology import Animal

@dataclass(frozen=True)
class RetiredReactiveEnergy:
    """An inert energy owner after its rigid-body/thermal node disappears.

    The chemical parcel stays in ``reactive_objects`` and retains its full
    chemical inventory; this record preserves only sensible heat, the identity
    of its original spatial gas/heat field and any detached fusion reservoirs.
    It does not apply any new reaction kinetics or move an orphan gas parcel.
    """
    flow_id: str
    heat_field_id: str
    sensible_j: float
    phase_water_ids: tuple[str, ...] = ()
    temperature_k: float | None = None  # Stored at retirement; v9 lacks this field.

    def to_dict(self):
        return dict(flow_id=self.flow_id, heat_field_id=self.heat_field_id,
                    sensible_j=self.sensible_j, phase_water_ids=list(self.phase_water_ids),
                    temperature_k=self.temperature_k)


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

class CoupledSimulator:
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
                               native_contact_mode='reject',ballistic_ccd=False):
        """Run a FULL multi-step candidate atomically, without touching owner.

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
        if native is not None:
            if not getattr(native,'_default_chrono',False):
                raise RuntimeError('custom native runtime cannot be cloned for batch')
            if native_contact_mode!='observe_only':
                raise RuntimeError('native transaction requires observe_only mode')
        baseline=self.to_dict()
        candidate=type(self).from_dict(baseline)
        candidate.enable_stage_trace(max_entries=trace_entries,capture_replay=False)
        h=total/n
        try:
            if native is not None:
                candidate.world.use_native_mechanics('chrono')
            original_budgets=closed_budgets(candidate)
            for _ in range(n):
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
        large 3D grids. The default PyChrono solver is RECREATED from
        authoritative World body state; its warm-start/contact-cache state is
        not cloned. Custom native factories and backends are rejected.
        """
        original_native=self.world._native_runtime
        if original_native is not None:
            if not getattr(original_native,'_default_chrono',False):
                raise RuntimeError('custom native runtime cannot be safely cloned')
            if native_contact_mode!='observe_only':
                raise RuntimeError('native transactional step requires observe_only contact mode')
        if (isinstance(trace_entries,bool) or not isinstance(trace_entries,int)
            or trace_entries<1):
            raise ValueError('trace_entries must be a positive integer')
        before=self.to_dict()
        candidate=type(self).from_dict(before)
        candidate.enable_stage_trace(max_entries=trace_entries,
                                     capture_replay=False)
        try:
            if original_native is not None:
                # Actual solver and terrain are reconstructed in the isolated
                # candidate; the original native instance remains untouched.
                candidate.world.use_native_mechanics('chrono')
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

    def _preflight_thermal_partition(self, body_id):
        """Allow only isolated thermal nodes, never orphan other state owners.

        World may split a World.mixture by mass already, but linked coupled
        state (reactors, heat/gas fields, circuits, thermal edges, phase water)
        cannot be repartitioned by a single temperature and must fail closed.
        """
        if self._approved_thermal_split is not None:
            raise RuntimeError('nested thermal topology changes are unsupported')
        if body_id not in self.thermal:
            raise ValueError('a registered thermal node is required')
        if body_id not in self.world.geometry or body_id not in self.world.mechanics.bodies:
            raise ValueError('thermal split requires registered voxel geometry')
        node=self.thermal[body_id]
        body=self.world.mechanics.bodies[body_id]
        if not math.isclose(node.mass,body.mass,rel_tol=1e-10,abs_tol=1e-10):
            raise RuntimeError('thermal and mechanical mass disagree; reconcile before splitting')
        if not all(math.isfinite(x) for x in (node.energy_j,node.temp_k,node.area)):
            raise ValueError('nonfinite thermal owner')
        # Temporarily omit the sole safe owner to reuse the full existing
        # guard contract. No physical state or energy is moved in preflight.
        del self.thermal[body_id]
        try:
            self._guard_topology(body_id)
        finally:
            self.thermal[body_id]=node
        return node

    def _partition_thermal(self, body_id, node, children):
        if not children:
            return []
        total=sum(self.world.mechanics.bodies[key].mass for key in children)
        if not math.isclose(total,node.mass,rel_tol=1e-10,abs_tol=1e-10):
            raise RuntimeError('fragment mass changed during thermal split')
        # Equivalent heat capacity is kept constant per kg. This preserves
        # total node enthalpy at fixed temperature even for mixed materials;
        # a composition-resolved heat-capacity law is still future work.
        new_nodes={}
        for key in children:
            body=self.world.mechanics.bodies[key]
            portion=body.mass/node.mass
            new_nodes[key]=ThermalNode(key,body.mass,node.heat_capacity,node.temp_k,
                                       node.emissivity,node.area*portion)
        energy_after=sum(t.energy_j for t in new_nodes.values())
        if not math.isclose(energy_after,node.energy_j,rel_tol=1e-10,abs_tol=1e-8):
            raise AssertionError('thermal energy was not preserved by fragment split')
        self.thermal.pop(body_id)
        self.thermal.update(new_nodes)
        for key in children:
            self.world.mechanics.bodies[key].temperature=node.temp_k
        return children

    def split_disconnected_thermal(self, body_id):
        """Safely split an already disconnected voxel with an isolated heat owner."""
        node=self._preflight_thermal_partition(body_id)
        self._approved_thermal_split=body_id
        try:
            children=self.world.split_disconnected(body_id)
        finally:
            self._approved_thermal_split=None
        return self._partition_thermal(body_id,node,children)

    def fracture_thermal(self, body_id, point, normal, work_j):
        """Finite-work plane-cut proxy with explicit thermal energy repartition."""
        node=self._preflight_thermal_partition(body_id)
        self._approved_thermal_split=body_id
        try:
            children=self.world.fracture(body_id,point,normal,work_j)
        finally:
            self._approved_thermal_split=None
        return self._partition_thermal(body_id,node,children)

    def register_terrain_water(self, origin_xy, shape, dx, initial_depth_m=0.):
        """Sample World terrain onto a conservative local water routing grid.

        Water depth and sampled bed use identical X/Y cell indexing. Terrain
        remains read-only for routing; erosion and infiltration require an
        explicit future mass/energy owner and are not claimed here.
        """
        if self.world.terrain is None:
            raise RuntimeError('enable world terrain before registering terrain water')
        if self.water is not None:
            raise ValueError('water field already registered')
        if not math.isfinite(float(initial_depth_m)) or initial_depth_m<0:
            raise ValueError('invalid initial surface water depth')
        bed=self.world.terrain.grid(origin_xy,shape,dx)
        self.water=SurfaceWater(np.full(bed.shape,float(initial_depth_m)),bed,float(dx))
        self.water_origin_xy=tuple(float(v) for v in origin_xy)
        return self.water

    def register_terrain_sediment(self, *, initial_bed_depth_m=.08,
                                  dry_density_kg_m3=1600.,
                                  erosion_rate_m_s=2e-5,
                                  settling_rate_s=.02):
        """Opt-in finite sediment owner attached to authoritative terrain.

        Refuse unsupported native dynamic terrain and mismatched water grids.
        The procedural geological substrate is not consumed by this model.
        """
        if self.world.terrain is None or self.water is None:
            raise RuntimeError('sediment requires shared terrain and surface water')
        if self.world._native_runtime is not None:
            raise RuntimeError('native terrain cannot synchronize dynamic sediment')
        if self.world.terrain.sediment_layer is not None:
            raise ValueError('sediment layer already registered')
        layer=TerrainSedimentLayer.uniform(
            self.water.depth.shape,self.water_origin_xy,self.water.dx,
            initial_bed_depth_m,dry_density_kg_m3=dry_density_kg_m3,
            erosion_rate_m_s=erosion_rate_m_s,
            settling_rate_s=settling_rate_s)
        self.world.terrain.sediment_layer=layer
        # All previously rooted plants and their static collision geometry
        # must move immediately to the raised soil surface, not on first rain.
        self._refresh_mobile_terrain()
        return layer

    def _refresh_mobile_terrain(self):
        """Keep water, local roots and existing static stem colliders in one world."""
        if (self.world.terrain is None or
            (self.world.terrain.sediment_layer is None
             and self.world.terrain.snowpack is None)):
            return
        if self.water is None:
            raise RuntimeError('mobile terrain lost its water field')
        self.water.terrain=self.world.terrain.grid(
            self.water_origin_xy,self.water.depth.shape,self.water.dx)
        if self.local_plants is not None:
            for plant in self.local_plants.plants.values():
                x,y,old_z=plant.position_m
                new_z=self.world.terrain.height(x,y)
                plant.position_m=(x,y,new_z)
                link=self.plant_colliders.get(plant.id)
                if link is not None:
                    self.world.mechanics.bodies[link.body_id].position[2]+=(new_z-old_z)

    def _mobile_soil(self):
        if (self.world.terrain is None
            or self.world.terrain.sediment_layer is None or self.water is None):
            raise RuntimeError('terrain material transfer needs a registered finite sediment owner')
        if self.world._native_runtime is not None:
            raise RuntimeError('mobile terrain is not supported by the native collision cache')
        return self.world.terrain.sediment_layer

    def mobile_soil_and_debris_mass_kg(self):
        """Audit SAME-material soil in the mobile terrain and detached debris."""
        layer=self._mobile_soil()
        return layer.total_mass_kg+float(self.world.debris.get('soil',{}).get('mass_kg',0.))

    def excavate_soil(self,at_xy,radius_m,work_j,*,tool_material='iron'):
        """Remove finite, tool-work-limited loose soil; transfer to SOIL debris.

        This is a physical inventory operation for explicit tool/agent
        simulators, NOT a cognitive recipe or an instant agent action.
        Consolidated lithology below this finite deposit cannot be mined here.
        """
        layer=self._mobile_soil()
        xy=np.asarray(at_xy,dtype=float)
        radius=float(radius_m)
        work=float(work_j)
        if (xy.shape!=(2,) or not np.isfinite(xy).all() or
            not math.isfinite(radius) or radius<=0 or
            not math.isfinite(work) or work<0):
            raise ValueError('invalid finite terrain excavation coordinates/work')
        tool=get_material(tool_material)
        soil=get_material('soil')
        ratio=min(1.,tool.hardness/max(soil.hardness,1.))
        # Quasi-static shear resistance has dimensions Pa = J/m^3.
        # The pre-existing abrasion coefficient specific_wear (m^3/J)
        # represented high-energy surface wear, NOT loose soil digging.
        # A reference factor of 2 represents nonideal cutting/shear work.
        resistance_j_m3=max(1.,2.*soil.yield_strength)
        energy_limited_volume=work*ratio/resistance_j_m3
        if not math.isfinite(energy_limited_volume):
            raise ValueError('terrain removal energy budget is not finite')
        i,j=np.indices(layer.bed_m3.shape)
        cx=layer.origin_xy[0]+(i+.5)*layer.dx
        cy=layer.origin_xy[1]+(j+.5)*layer.dx
        mask=(cx-xy[0])**2+(cy-xy[1])**2<=radius**2
        if not mask.any():
            raise ValueError('excavation footprint is outside finite mobile soil')
        available=float(layer.bed_m3[mask].sum())
        if available<=0 or energy_limited_volume<=0:
            return 0.
        volume=min(available,energy_limited_volume)
        fraction=volume/available
        transfer=layer.bed_m3[mask]*fraction
        removed=float(transfer.sum())*layer.dry_density
        if not math.isfinite(removed):
            raise FloatingPointError('nonfinite loose soil excavation')
        # The source and destination quantities are both checked before
        # applying the paired mass transfer.
        debris=self.world.debris.get('soil',{'mass_kg':0.,'momentum_kg_m_s':[0.,0.,0.]})
        next_mass=float(debris['mass_kg'])+removed
        if not math.isfinite(next_mass):
            raise FloatingPointError('soil debris ledger overflow')
        layer.bed_m3[mask]-=transfer
        ledger=self.world.debris.setdefault('soil',{'mass_kg':0.,
                                                     'momentum_kg_m_s':[0.,0.,0.]})
        ledger['mass_kg']=next_mass
        self.diagnostics.terrain_excavated_mass_kg+=removed
        self.diagnostics.terrain_excavation_work_j+=work*(volume/energy_limited_volume)
        self._refresh_mobile_terrain()
        return removed

    def enable_terrain_impact_excavation(self, *, min_impact_speed_m_s=.5,
                                         dissipated_energy_fraction=.25):
        """Opt into CPU contact-driven loose soil disturbance.

        Ground impact energy is bounded by BOTH normal impulse energy and
        available preimpact translational kinetic energy. It is NOT measured
        fracture work. No excavation occurs for resting contact, snow, bedrock
        or unsupported native impacts.
        """
        self._mobile_soil()
        speed=float(min_impact_speed_m_s)
        fraction=float(dissipated_energy_fraction)
        if (not math.isfinite(speed) or speed<=0 or
            not math.isfinite(fraction) or not 0<fraction<=1):
            raise ValueError('invalid impact excavation threshold or energy fraction')
        self.terrain_impact_params=dict(
            min_impact_speed_m_s=speed,
            dissipated_energy_fraction=fraction)
        return dict(self.terrain_impact_params)

    def _terrain_contact_excavation(self,contacts):
        params=self.terrain_impact_params
        if params is None:
            return
        layer=self._mobile_soil()
        for c in contacts:
            if c.b is not None or c.impulse<=0:
                continue
            speed=abs(float(c.relative_speed))
            impulse=float(c.impulse)
            if not math.isfinite(speed) or not math.isfinite(impulse):
                raise FloatingPointError('nonfinite ground impact data')
            if speed<params['min_impact_speed_m_s']:
                continue
            body=self.world.mechanics.bodies.get(c.a)
            if body is None or body.static:
                continue
            xy=np.asarray(c.point,dtype=float)[:2]
            if (xy.shape!=(2,) or not np.isfinite(xy).all()
                or self.world.surface_at(float(xy[0]),float(xy[1])).material!='soil'):
                continue
            # Never attempt work outside the explicit mobile sediment patch.
            i=(xy[0]-layer.origin_xy[0])/layer.dx-.5
            j=(xy[1]-layer.origin_xy[1])/layer.dx-.5
            if not (-.5<=i<layer.bed_m3.shape[0]-.5 and
                    -.5<=j<layer.bed_m3.shape[1]-.5):
                continue
            energy=min(.5*body.mass*speed**2,
                       impulse**2/max(2*body.mass,1e-12),1e7)
            work=energy*params['dissipated_energy_fraction']
            if work<=0:
                continue
            radius=max(body.radius, .75*self.water.dx)
            removed=self.excavate_soil(xy,radius,work,
                                       tool_material=body.material)
            if removed>0:
                self.diagnostics.terrain_contact_excavations+=1

    def place_soil_debris(self,cell,mass_kg,*,suspended=False):
        """Put explicitly detached stationary soil into bed or wetted water.

        Unknown kinetic momentum is never silently discarded. A moving
        fragment needs an external collision/settling handoff before this API.
        """
        layer=self._mobile_soil()
        if (len(cell)!=2 or any(isinstance(v,bool) or not isinstance(v,(int,np.integer))
                               for v in cell)):
            raise ValueError('invalid soil placement cell')
        i,j=map(int,cell)
        if not (0<=i<layer.bed_m3.shape[0] and 0<=j<layer.bed_m3.shape[1]):
            raise ValueError('soil placement outside finite terrain')
        mass=float(mass_kg)
        if not math.isfinite(mass) or mass<0:
            raise ValueError('invalid soil debris transfer mass')
        if mass==0:return 0.
        debris=self.world.debris.get('soil')
        if debris is None or mass>float(debris['mass_kg'])+1e-10:
            raise ValueError('not enough detached soil in debris owner')
        momentum=np.asarray(debris.get('momentum_kg_m_s',[0,0,0]),dtype=float)
        if momentum.shape!=(3,) or not np.isfinite(momentum).all() or np.linalg.norm(momentum)>1e-12:
            raise RuntimeError('cannot silently discard debris linear momentum during placement')
        if suspended and self.water.depth[i,j]<=1e-9:
            raise ValueError('cannot suspend detached soil in a dry cell')
        amount=mass/layer.dry_density
        array=layer.suspended_m3 if suspended else layer.bed_m3
        if not math.isfinite(float(array[i,j]+amount)) or (
            not suspended and (array[i,j]+amount)/layer.dx**2>10.):
            raise ValueError('placed soil exceeds finite supported layer thickness')
        array[i,j]+=amount
        debris['mass_kg']=max(0.,float(debris['mass_kg'])-mass)
        self.diagnostics.terrain_placed_mass_kg+=mass
        self._refresh_mobile_terrain()
        return mass

    def register_snowpack(self, *, initial_swe_depth_m=0.,
                          snow_density_kg_m3=300.,
                          melt_rate_m_s_k=2e-7):
        """Register winter snow as an additional finite water owner.

        Initial SWE is part of the initial inventory. Every later snowfall
        draws from the finite atmospheric reservoir of HydrologicCycle.
        """
        if (self.world.terrain is None or self.water is None
            or self.soil_water is None or self.hydrologic_cycle is None):
            raise RuntimeError('snowpack needs terrain and finite water cycle')
        if self.world._native_runtime is not None:
            raise RuntimeError('native terrain cannot synchronize changing snow')
        if self.world.terrain.snowpack is not None:
            raise ValueError('snowpack already registered')
        snow=Snowpack2D.uniform(
            self.water.depth.shape,self.water_origin_xy,self.water.dx,
            initial_swe_depth_m=initial_swe_depth_m,
            snow_density_kg_m3=snow_density_kg_m3,
            melt_rate_m_s_k=melt_rate_m_s_k)
        self.world.terrain.snowpack=snow
        self._refresh_mobile_terrain()
        return snow

    def link_snow_thermal_melt(self,body_id,cell,*,conductance_w_k=100.,reach_m=.05):
        """A heat-owning physical body may melt only its adjacent finite snow."""
        if self.world._native_runtime is not None:
            raise RuntimeError('dynamic snow heat requires CPU terrain')
        if body_id not in self.thermal or body_id not in self.world.mechanics.bodies:
            raise ValueError('snow heat source needs a registered thermal body')
        if self.world.terrain is None or self.world.terrain.snowpack is None or self.water is None:
            raise ValueError('snow heat link requires finite snow and liquid water')
        link=SnowThermalLink(body_id,cell,conductance_w_k,reach_m)
        if link.cell[0]>=self.water.depth.shape[0] or link.cell[1]>=self.water.depth.shape[1]:
            raise ValueError('snow heat contact outside local grid')
        if any(l.body_id==body_id and l.cell==link.cell for l in self.snow_heat_links):
            raise ValueError('duplicate snow heat contact link')
        self.snow_heat_links.append(link)
        return link

    def _snow_heat_step(self,dt):
        """Paired body sensible heat -> snow fusion with finite staged budgets."""
        if not self.snow_heat_links:return
        seconds=float(dt)
        if not math.isfinite(seconds) or seconds<=0:
            raise ValueError('invalid snow heat integration time')
        if self.world.terrain is None or self.world.terrain.snowpack is None:
            raise RuntimeError('snow thermal links lost their snow owner')
        if self.world._native_runtime is not None or self.water is None:
            raise RuntimeError('snow heat needs CPU liquid/terrain owners')
        snow=self.world.terrain.snowpack
        staged_snow=snow.swe_m3.copy()
        staged_liquid=self.water.depth.copy()
        temps={key:float(self.thermal[key].temp_k)
               for key in {link.body_id for link in self.snow_heat_links}}
        heat_total=0.
        melt_total=0.
        for link in self.snow_heat_links:
            body=self.world.mechanics.bodies.get(link.body_id)
            node=self.thermal.get(link.body_id)
            if body is None or node is None:
                raise RuntimeError('snow heat link lost body or energy owner')
            i,j=link.cell
            if i>=staged_snow.shape[0] or j>=staged_snow.shape[1]:
                raise ValueError('snow thermal cell outside grid')
            x=snow.origin_xy[0]+(i+.5)*snow.dx
            y=snow.origin_xy[1]+(j+.5)*snow.dx
            ground=self.world.terrain.height(x,y)
            distance=float(np.linalg.norm(body.position-np.array((x,y,ground))))
            if not math.isfinite(distance):
                raise FloatingPointError('invalid snow heat source position')
            if distance>body.radius+link.reach_m:continue
            temp=temps[link.body_id]
            capacity=float(node.mass*node.heat_capacity)
            if not math.isfinite(capacity) or capacity<=0 or not math.isfinite(temp) or temp<=0:
                raise ValueError('invalid local heat capacity or temperature')
            if temp<=FUSION_K or staged_snow[i,j]<=0:continue
            q=min(link.conductance_w_k*(temp-FUSION_K)*seconds,
                  capacity*(temp-FUSION_K),staged_snow[i,j]*MELT_J_PER_M3)
            if not math.isfinite(q) or q<0:
                raise FloatingPointError('invalid snow fusion work')
            moved=q/MELT_J_PER_M3
            staged_snow[i,j]-=moved
            staged_liquid[i,j]+=moved/(self.water.dx**2)
            temps[link.body_id]=temp-q/capacity
            heat_total+=q
            melt_total+=moved
        if (not np.isfinite(staged_snow).all() or not np.isfinite(staged_liquid).all()
            or (staged_snow< -1e-12).any() or (staged_liquid<0).any()
            or not all(math.isfinite(x) and x>0 for x in temps.values())):
            raise FloatingPointError('invalid staged thermal snow owners')
        water_before=float(snow.swe_m3.sum()+self.water.depth.sum()*self.water.dx**2)
        water_after=float(staged_snow.sum()+staged_liquid.sum()*self.water.dx**2)
        if not math.isclose(water_before,water_after,rel_tol=1e-12,abs_tol=1e-10):
            raise ArithmeticError('heat-driven snow melting created or lost water')
        self.water.depth=staged_liquid
        snow.swe_m3=staged_snow
        snow.linked_thermal_melt_j+=heat_total
        snow.total_melt_m3+=melt_total
        self.diagnostics.snow_linked_thermal_melt_j+=heat_total
        self.diagnostics.snow_melted_m3+=melt_total
        for key,temp in temps.items():
            self.thermal[key].temp_k=temp
            self.world.mechanics.bodies[key].temperature=temp
        if melt_total>0:self._refresh_mobile_terrain()

    def register_terrain_soil(self, *, depth_m=1., porosity=.35, saturation=.3,
                              infiltration_m_s=2e-6,
                              hydraulic_diffusivity_m2_s=0.):
        """A conserved water owner with the same XY grid as SurfaceWater."""
        if self.world.terrain is None or self.water is None:
            raise RuntimeError('enable terrain and register terrain water first')
        if self.soil_water is not None:
            raise ValueError('soil water grid already registered')
        soil=SoilWaterGrid.uniform(self.water.depth.shape,self.water.dx,
                                   depth_m=depth_m,porosity=porosity,
                                   saturation=saturation,infiltration_m_s=infiltration_m_s,
                                   hydraulic_diffusivity_m2_s=hydraulic_diffusivity_m2_s)
        self.soil_water=soil
        return soil

    def register_hydrologic_cycle(self, *, rainfall_rate_m_s=0.,
                                  evaporation_rate_m_s=0.,
                                  initial_atmospheric_water_m3=0.):
        """Finite regional atmospheric water reservoir and explicit transfers.

        Water added to the atmospheric owner is part of the INITIAL budget;
        after enabling the model, rain never draws water from an infinite bath.
        """
        if self.water is None or self.soil_water is None:
            raise RuntimeError('surface and soil water owners must be registered first')
        if self.hydrologic_cycle is not None:
            raise ValueError('hydrologic cycle already registered')
        cycle=HydrologicCycle(rainfall_rate_m_s,evaporation_rate_m_s)
        initial=float(initial_atmospheric_water_m3)
        if not math.isfinite(initial) or initial<0:
            raise ValueError('initial atmospheric water must be finite and nonnegative')
        self.soil_water.atmospheric_water_m3+=initial
        self.hydrologic_cycle=cycle
        return cycle

    def bind_plant_collider(self, plant_id, *, pitch_m=.1, max_voxels=512):
        """Attach a rooted, collidable biomass geometry to an individual plant.

        The same plant carbon inventory determines body mass. All collider
        updates are CPU-only and go through this coordinator, never through
        untracked World.engrave operations.
        """
        if self.world._native_runtime is not None:
            raise RuntimeError('dynamic plant collider updates require CPU mechanics')
        if self.local_plants is None or plant_id not in self.local_plants.plants:
            raise ValueError('register individual plant carbon before its collider')
        if plant_id in self.plant_colliders:
            raise ValueError('duplicate plant collider')
        body_id='plant:'+plant_id
        if body_id in self.world.mechanics.bodies:
            raise ValueError('plant collider body ID already used')
        link=PlantColliderLink(plant_id,body_id,pitch_m,max_voxels)
        plant=self.local_plants.plants[plant_id]
        solid=build_plant_solid(plant,link)
        position=np.asarray(plant.position_m,dtype=float)
        self.world.chunk_of(position)
        self.world.add_body(Body(body_id,position,material=solid.material,
                                 mass=solid.mass,static=True),solid)
        self.plant_colliders[plant_id]=link
        return link

    def _sync_plant_colliders(self):
        if not self.plant_colliders:
            return
        if self.world._native_runtime is not None:
            raise RuntimeError('dynamic plant colliders require CPU mechanics')
        for key,link in list(self.plant_colliders.items()):
            if self.local_plants is None or key not in self.local_plants.plants:
                raise RuntimeError('plant collider lost its authoritative carbon owner')
            plant=self.local_plants.plants[key]
            if plant.carbon_kg<=0:
                # Explicit owner-supervised retirement. No voxel debris is
                # generated: all carbon has already transferred to diet or
                # atmosphere, and the same embodied dry mass disappears.
                self.world.mechanics.remove(link.body_id)
                self.world.geometry.pop(link.body_id)
                del self.plant_colliders[key]
                continue
            replacement=build_plant_solid(plant,link)
            current=self.world.geometry[link.body_id]
            body=self.world.mechanics.bodies[link.body_id]
            if current.cells.shape!=replacement.cells.shape:
                # Rebuild from the same original root coordinate; never grow
                # from the (possibly elevated) body centre of mass.
                replacement.revision=current.revision+1
                self.world.geometry[link.body_id]=replacement
                body.position=np.asarray(plant.position_m,dtype=float).copy()
                self.world.refresh_body_geometry(link.body_id)
            elif current.effective_mass_kg!=replacement.effective_mass_kg:
                current.edit(effective_mass_kg=replacement.effective_mass_kg)
                self.world.refresh_body_geometry(link.body_id)

    def bind_regional_climate(self,region_x,region_y,*,rainfall_scale=1.,
                              insolation_scale=1.,temperature_offset_k=0.):
        """Drive actual local water/plant fields from the deterministic World
        region/day climate, without creating an infinite rainfall source.
        """
        if self.hydrologic_cycle is None or self.local_plants is None:
            raise RuntimeError('regional climate requires finite water cycle and plants')
        if self.regional_climate is not None:
            raise ValueError('regional climate is already bound')
        driver=RegionalClimateBoundary(region_x,region_y,rainfall_scale,
                                       insolation_scale,temperature_offset_k)
        driver.sample(self.world.seed,self.world.time)  # prevalidate
        self.regional_climate=driver
        return driver

    def _regional_climate_step(self):
        if self.regional_climate is None:
            return
        if self.hydrologic_cycle is None or self.local_plants is None:
            raise RuntimeError('regional climate lost its finite forcing owners')
        sample=self.regional_climate.sample(self.world.seed,self.world.time)
        self.ambient_k=sample['ambient_k']
        self.local_insolation=sample['insolation']
        self.hydrologic_cycle.rainfall_rate_m_s=sample['rain_m_s']

    def enable_plant_shadows(self,sun_direction_xyz=(.5,-.6,1.),*,
                             max_distance_m=80.,diffuse_fraction=.15):
        """Opt-in sunline shadowing for actual anchored individual plants."""
        if self.local_plants is None:
            raise RuntimeError('enable individual plants before sunlight shadow tracking')
        boundary=SunlightBoundary(sun_direction_xyz,max_distance_m,diffuse_fraction)
        self.sunlight_boundary=boundary
        return boundary

    def _plant_light_factors(self):
        if self.sunlight_boundary is None or self.local_plants is None:
            return None
        colliders={k:v.body_id for k,v in self.plant_colliders.items()}
        return light_factors(self.world,self.local_plants.plants,
                             self.sunlight_boundary,colliders)

    def register_local_plants(self, atmospheric_carbon_kg=100.):
        """Separate finite-carbon individual ecology; no aggregate biomass duplication."""
        if self.soil_water is None or self.world.terrain is None:
            raise RuntimeError('register terrain soil before individual plants')
        if self.local_plants is not None:
            raise ValueError('plant system already registered')
        self.local_plants=PlantPopulation(atmospheric_carbon_kg)
        return self.local_plants

    def add_local_plant(self, plant_id, species, cell, initial_carbon_kg):
        if self.local_plants is None or self.soil_water is None:
            raise RuntimeError('register local plant system first')
        cell=tuple(cell)
        if (len(cell)!=2 or any(not isinstance(c,int) or c<0 or
            c>=self.soil_water.water_m3.shape[i] for i,c in enumerate(cell))):
            raise ValueError('plant cell outside soil grid')
        ox,oy=self.water_origin_xy
        x=ox+(cell[0]+.5)*self.water.dx
        y=oy+(cell[1]+.5)*self.water.dx
        plant=IndividualPlant(plant_id,species,cell,(x,y,self.world.terrain.height(x,y)),
                              initial_carbon_kg)
        self.local_plants.add_plant(plant)
        return plant

    def register_physical_animal(self, animal_id, *, species='deer',
                                 position=(64.,64.), stored_energy_j=3e6):
        """Attach a 3D colliding body, a finite energy reserve and rule motor.

        The physics body is a sphere approximating the animal's overall mass;
        all motion thereafter is mechanically integrated. No trained animal
        cognitive model or implicit food mass source is involved.
        """
        if self.world._native_runtime is not None:
            raise RuntimeError('physical animal controller currently requires CPU mechanics')
        if animal_id in self.physical_animals or species not in SPECIES_BODY:
            raise ValueError('duplicate animal or unsupported species')
        if animal_id in self.world.animals and self.world.animals[animal_id].species!=species:
            raise ValueError('animal species identity conflict')
        if not isinstance(animal_id,str) or not animal_id:
            raise ValueError('invalid animal identifier')
        xy=np.asarray(position,dtype=float)
        if xy.shape!=(2,) or not np.isfinite(xy).all():
            raise ValueError('invalid animal spawn position')
        self.world.chunk_of([xy[0],xy[1],0.])
        if not math.isfinite(float(stored_energy_j)) or stored_energy_j<=0:
            raise ValueError('animal energy reservoir must be positive')
        mass,radius,max_speed=SPECIES_BODY[species]
        body_id='animal:'+animal_id
        if body_id in self.world.mechanics.bodies:
            raise ValueError('animal body identifier already in use')
        floor=self.world.surface_at(*xy).height_m
        start=np.array([xy[0],xy[1],floor+radius+.01],dtype=float)
        animal=self.world.animals.get(animal_id)
        if animal is None:animal=Animal(animal_id,species,start.copy(),energy=1.)
        organism=Organism(animal_id,mass,float(stored_energy_j)*animal.energy,
                          blood_kg=max(.15,mass*.06))
        state=PhysicalAnimalState(animal_id,body_id,organism,max_speed,
                                  max_force_n=mass*4.,
                                  initial_energy_j=float(stored_energy_j))
        self.world.add_body(Body(body_id,start,radius=radius,mass=mass,
                                 material='flesh',temperature=organism.temperature_k))
        animal.position=start.copy()
        self.world.animals[animal_id]=animal
        self.physical_animals[animal_id]=state
        return state

    def set_physical_animal_goal(self, animal_id, target_xy):
        if animal_id not in self.physical_animals:
            raise KeyError('unknown physical animal')
        if target_xy is not None:
            xy=np.asarray(target_xy,dtype=float)
            if xy.shape!=(2,) or not np.isfinite(xy).all():
                raise ValueError('invalid physical animal goal')
            self.world.chunk_of([*xy,0.])
        self.physical_animals[animal_id].set_goal(target_xy)

    def register_grazing_link(self, animal_id, plant_id, *,
                              carbon_rate_kg_s=2e-4, reach_m=1.5):
        """Bind individual-food identity and physical reach; no global telefeeding."""
        if (self.local_plants is None or animal_id not in self.physical_animals
            or plant_id not in self.local_plants.plants):
            raise ValueError('grazing requires a registered animal and food plant')
        if any(link.animal_id==animal_id and link.plant_id==plant_id
               for link in self.grazing_links):
            raise ValueError('duplicate grazing link')
        link=GrazingLink(animal_id,plant_id,carbon_rate_kg_s,reach_m)
        self.grazing_links.append(link)
        return link

    def _animal_grazing_step(self,dt):
        if not self.grazing_links:
            return
        import numpy as _np
        if self.local_plants is None:
            raise RuntimeError('grazing links lost their plant carbon owner')
        for link in self.grazing_links:
            state=self.physical_animals[link.animal_id]
            if not state.organism.physically_viable:
                continue
            body=self.world.mechanics.bodies[state.body_id]
            plant=self.local_plants.plants[link.plant_id]
            distance=float(_np.linalg.norm(body.position-plant.position_m))
            if distance>link.reach_m:
                continue
            taken=self.local_plants.graze(link.animal_id,link.plant_id,
                                         link.carbon_rate_kg_s*dt)
            state.feed_from_plant_carbon(taken)
            self.diagnostics.dietary_carbon_grazed_kg+=taken
            animal=self.world.animals[link.animal_id]
            animal.energy=float(_np.clip(state.organism.stored_energy_j/
                                         state.initial_energy_j,0.,1.))
            if taken>0:animal.action='graze'
        self._sync_plant_colliders()

    def _animal_force_step(self,dt):
        if self.physical_animals and self.world.mechanics_backend!='cpu':
            raise RuntimeError('physical animal gait requires CPU mechanics; native not implemented')
        for state in self.physical_animals.values():
            state.apply_traction(self.world,dt)

    def _animal_state_step(self,dt,contacts):
        for state in self.physical_animals.values():
            carbon=state.after_mechanics(self.world,dt,self.ambient_k,contacts)
            if carbon>0:
                if self.local_plants is None:
                    raise RuntimeError('animal dietary carbon owner missing')
                returned=self.local_plants.respire_animal(state.animal_id,carbon)
                if not math.isclose(returned,carbon,rel_tol=1e-9,abs_tol=1e-12):
                    raise RuntimeError('dietary carbon and metabolic energy ownership disagree')
                self.diagnostics.dietary_carbon_respired_kg+=returned

    def register_thermal(self,body_id,area=1.):
        b=self.world.mechanics.bodies[body_id]
        mat=get_material(b.material)
        self.thermal[body_id]=ThermalNode(body_id,b.mass,mat.heat_capacity,b.temperature,mat.emissivity,area)
        return self.thermal[body_id]
    def connect_thermal(self,a,b,conductance_w_k):
        if a not in self.thermal or b not in self.thermal:raise ValueError('unknown thermal object')
        self.thermal_edges.append((a,b,float(conductance_w_k)))
    def register_contact_heat(self,body_id,fraction):
        """Declare the fraction of each measured collision loss heated into a body."""
        if body_id not in self.thermal or body_id not in self.world.mechanics.bodies:
            raise ValueError('contact heat requires an existing body thermal owner')
        if body_id in self.contact_heat_fractions:
            raise ValueError('duplicate contact heat registration')
        if isinstance(fraction,(bool,np.bool_)):
            raise ValueError('invalid contact heat fraction')
        try:
            share=float(fraction)
        except (TypeError,ValueError,OverflowError) as exc:
            raise ValueError('invalid contact heat fraction') from exc
        if not math.isfinite(share) or not 0<share<=1:
            raise ValueError('invalid contact heat fraction')
        self.contact_heat_fractions[body_id]=share

    def register_contact_grid_heat(self,body_id,field_id,origin_xyz,fraction):
        """Map a body's measured impact heat into a collocated 3D heat grid.

        The heat grid is an existing real HeatField3D owner. Its zero-indexed
        first cell covers [origin, origin+dx) along all three world axes.
        Only actual contact points inside this volume can receive Joules.
        """
        if body_id not in self.world.mechanics.bodies:
            raise ValueError('contact grid heat needs an existing body')
        if field_id not in self.heat_fields:
            raise ValueError('contact grid heat requires a registered heat field')
        if body_id in self.contact_grid_heat_links:
            raise ValueError('duplicate contact grid heat source')
        try:
            values=tuple(origin_xyz)
        except (TypeError,ValueError) as exc:
            raise ValueError('contact grid heat origin requires XYZ coordinates') from exc
        if (len(values)!=3 or any(isinstance(v,(bool,np.bool_))
            for v in values)):
            raise ValueError('contact grid heat origin requires finite XYZ')
        try:
            origin=tuple(float(x) for x in values)
        except (TypeError,ValueError,OverflowError) as exc:
            raise ValueError('contact grid heat origin requires finite XYZ') from exc
        if not all(math.isfinite(x) for x in origin):
            raise ValueError('contact grid heat origin requires finite XYZ')
        if isinstance(fraction,(bool,np.bool_)):
            raise ValueError('invalid contact grid heat fraction')
        try:
            share=float(fraction)
        except (TypeError,ValueError,OverflowError) as exc:
            raise ValueError('invalid contact grid heat fraction') from exc
        if not math.isfinite(share) or not 0<share<=1:
            raise ValueError('invalid contact grid heat fraction')
        self.contact_grid_heat_links[body_id]=(field_id,origin,share)

    def register_grasp_heat(self,grasp_id,fraction_a,fraction_b):
        """Route an identified physical spring dashpot's lost Joules to its bodies."""
        if not isinstance(grasp_id,str) or not grasp_id:
            raise ValueError('grasp heat needs a valid persistent grasp ID')
        if grasp_id in self.grasp_heat_links:
            raise ValueError('duplicate grasp heat link')
        grasp=next((g for g in self.world.mechanics.grasps
                    if g.id==grasp_id),None)
        if grasp is None:
            raise ValueError('grasp heat requires a live physical grasp')
        shares=[]
        for value in (fraction_a,fraction_b):
            if isinstance(value,(bool,np.bool_)):
                raise ValueError('grasp heat fractions must be finite 0..1')
            try:
                x=float(value)
            except (TypeError,ValueError,OverflowError) as exc:
                raise ValueError('grasp heat fractions must be finite 0..1') from exc
            if not math.isfinite(x) or not 0<=x<=1:
                raise ValueError('grasp heat fractions must be finite 0..1')
            shares.append(x)
        if not 0<math.fsum(shares)<=1:
            raise ValueError('grasp heat fractions must sum to within (0,1]')
        if any(share>0 and body not in self.thermal
               for share,body in zip(shares,(grasp.a,grasp.b))):
            raise ValueError('grasp heat recipient requires a body ThermalNode')
        self.grasp_heat_links[grasp_id]=(
            grasp.a,grasp.b,shares[0],shares[1])

    def attach_reactive_object(self,body_id:str,parcel:ReactiveObject):
        """Use one condensed-phase mass as the structural bulk body mass.
        Nearby gas inventory remains in parcel, not as part of rigid-body mass.
        Requires same body not already attached to the older isolated chemistry.
        """
        if body_id not in self.world.mechanics.bodies:raise ValueError('unknown body')
        if body_id not in self.thermal:raise ValueError('register a body thermal node first')
        if body_id in self.world.mixture:raise ValueError('duplicate chemical state owner')
        if parcel.condensed.mass_kg<=0:raise ValueError('reactive body needs condensed matter')
        b=self.world.mechanics.bodies[body_id]
        if body_id in self.world.geometry:
            self.world.geometry[body_id].edit(effective_mass_kg=parcel.condensed.mass_kg)
            self.world.refresh_body_geometry(body_id)
        else:
            b.mass=parcel.condensed.mass_kg
        self.thermal[body_id].mass=b.mass
        self.reactive_objects[body_id]=parcel

    def register_acoustic_wavefield(self, field_id, field):
        """Register a separate linear pressure/air-velocity wave subdomain."""
        if not isinstance(field_id,str) or not field_id:
            raise ValueError('invalid acoustic wavefield id')
        if not isinstance(field,AcousticWaveField3D):
            raise TypeError('expected AcousticWaveField3D')
        if field_id in self.acoustic_wavefields:
            raise ValueError('duplicate acoustic wavefield')
        self.acoustic_wavefields[field_id]=field
        return field

    def link_world_audio_to_wavefield(self, field_id, origin_m,
                                      *, gain_pa_per_pa_m=1.):
        """Map new World.emit events once to pressure pulses in a finite 3D field.

        Events that existed before registration are excluded by design,
        preventing accidental replay of old audio. Both this source
        interpretation and its conversion gain are explicit and opt-in.
        """
        if field_id not in self.acoustic_wavefields:
            raise ValueError('unknown acoustic wavefield')
        if field_id in self.acoustic_source_links:
            raise ValueError('duplicate acoustic source link')
        link=AcousticSourceLink(field_id,origin_m,gain_pa_per_pa_m,
                                event_cursor=len(self.world.acoustics.events))
        self.acoustic_source_links[field_id]=link
        return link

    def _acoustic_wave_step(self,dt):
        for f in self.acoustic_wavefields.values():f.required_substeps(dt)
        # Collect all candidate updates before advancing any acoustic field.
        # Sources are added at the caller-step boundary. Sub-cell geometry,
        # continuous source forcing and frequency-dependent calibrated
        # emission remain future work.
        for key,link in self.acoustic_source_links.items():
            field=self.acoustic_wavefields[key]
            events=self.world.acoustics.events
            if len(events)<link.event_cursor:
                raise RuntimeError('acoustic event history was pruned; cannot preserve exactly-once delivery')
            end=link.event_cursor
            while end<len(events) and events[end].emit_time<=self.world.time+1e-12:
                event=events[end]
                point=link.cell_for(event.source,field)
                if (point is not None and math.isfinite(float(event.amplitude_pa_m))
                    and event.amplitude_pa_m>=0 and
                    math.isfinite(float(event.frequency_hz))
                    and math.isfinite(float(event.duration_s))
                    and event.frequency_hz>0 and event.duration_s>0):
                    before=field.energy_j
                    field.add_pressure_pulse(point,event.amplitude_pa_m*link.gain_pa_per_pa_m)
                    delta=field.energy_j-before
                    link.source_energy_j+=delta
                    link.deposited_events+=1
                    self.diagnostics.acoustic_wave_source_energy_j+=delta
                    self.diagnostics.acoustic_wave_source_events+=1
                elif point is not None:
                    raise ValueError('invalid acoustic source amplitude or duration')
                end+=1
            link.event_cursor=end
        for f in self.acoustic_wavefields.values():f.step(dt)

    def register_maxwell(self, field_id, field):
        """Register source-free periodic electromagnetic subdomain."""
        if not isinstance(field_id,str) or not field_id:
            raise ValueError('invalid Maxwell field id')
        if not isinstance(field,PeriodicMaxwell3D):
            raise TypeError('expected a PeriodicMaxwell3D field')
        if field_id in self.maxwell_fields:
            raise ValueError('duplicate Maxwell field')
        self.maxwell_fields[field_id]=field
        return field

    def _maxwell_step(self,dt):
        # Ensure all field CFLs can be met before mutating the first owner.
        for f in self.maxwell_fields.values():
            f.required_substeps(dt)
        for f in self.maxwell_fields.values():
            f.step(dt)

    def register_gas_field(self, fluid_id, diffusion_m2_s=1e-5):
        """Attach a closed-domain gas species inventory to a local MAC flow.

        Species can optionally supply oxygen to a registered reactive parcel,
        but still do not affect density, pressure or fluid velocities.
        """
        if fluid_id not in self.fluid_fields:
            raise ValueError('unknown local fluid field')
        if fluid_id in self.gas_fields:
            raise ValueError('gas field already registered')
        flow=self.fluid_fields[fluid_id]
        field=GasSpeciesField3D(flow.shape,flow.dx,diffusion_m2_s)
        self.gas_fields[fluid_id]=field
        return field

    def link_reactive_gas(self,body_id,fluid_id,cell,species=('CO2','H2O'),release_fraction=1.):
        """Release a bounded fraction of selected parcel gas into a 3D cell.

        The parcel loses exactly the deposited moles. Any existing gas of the
        selected species may be released, not just new reaction products.
        A fractional release is per *coupling step*, not a rate-invariant law.
        """
        if any(link.body_id == body_id for link in self.surface_exchange_links):
            raise ValueError('surface exchange and fixed-cell gas emission are mutually exclusive')
        if body_id not in self.reactive_objects:
            raise ValueError('unknown reactive source')
        if fluid_id not in self.gas_fields or fluid_id not in self.fluid_fields:
            raise ValueError('unknown gas/flow field')
        field=self.gas_fields[fluid_id]
        cell=field._valid_cell(cell)
        species=tuple(species)
        if not species or len(set(species))!=len(species) or any(s not in GASEOUS for s in species):
            raise ValueError('gas link requires unique supported gas species')
        if not math.isfinite(release_fraction) or not 0<=release_fraction<=1:
            raise ValueError('gas release fraction must be between 0 and 1')
        if any(link[0]==body_id and link[1]==fluid_id for link in self.gas_source_links):
            raise ValueError('duplicate gas source link')
        self.gas_source_links.append((body_id,fluid_id,cell,species,float(release_fraction)))

    def link_reactive_oxygen(self, body_id, fluid_id, cell, max_moles_per_s):
        """Allow a reactor to draw O2 from an adjacent gas cell per time step.

        Oxygen not consumed by reactions is returned to the *same cell* before
        gas transport.  This avoids accumulating unused gas inside the parcel.
        The limited uptake rate is an explicit user parameter, not a resolved
        diffusion boundary layer / flame-front model.
        """
        if any(link.body_id == body_id for link in self.surface_exchange_links):
            raise ValueError('surface exchange and fixed-cell oxygen are mutually exclusive')
        if body_id not in self.reactive_objects or body_id not in self.thermal:
            raise ValueError('unknown reactive body')
        if fluid_id not in self.gas_fields:
            raise ValueError('unknown gas field')
        cell = self.gas_fields[fluid_id]._valid_cell(cell)
        rate = float(max_moles_per_s)
        if not math.isfinite(rate) or rate <= 0:
            raise ValueError('oxygen uptake rate must be finite and positive')
        if any(body == body_id for body, _, _, _ in self.oxygen_links):
            raise ValueError('duplicate oxygen supply for body')
        self.oxygen_links.append((body_id, fluid_id, cell, rate))

    def link_reaction_heat(self, body_id, field_id, cell, fraction=1.):
        """Route a fraction of reaction heat into a local 3D temperature cell.

        The complementary fraction enters the existing lumped ThermalNode.
        Both are sensible-heat approximations; gas enthalpy is not transported.
        """
        if any(link.body_id == body_id for link in self.surface_exchange_links):
            raise ValueError('surface exchange and fixed-cell heat are mutually exclusive')
        if body_id not in self.reactive_objects or body_id not in self.thermal:
            raise ValueError('unknown reactive body')
        if field_id not in self.heat_fields:
            raise ValueError('unknown heat field')
        field = self.heat_fields[field_id]
        try:
            indices = tuple(cell)
        except TypeError as exc:
            raise ValueError('heat cell requires three integer indices') from exc
        if len(indices) != 3 or any(not isinstance(i, (int, np.integer))
                                     or isinstance(i, (bool, np.bool_)) or i < 0 or i >= n
                                     for i, n in zip(indices, field.temperature.shape)):
            raise ValueError('heat cell outside grid')
        if not math.isfinite(fraction) or not 0 <= fraction <= 1:
            raise ValueError('reaction heat fraction must be between 0 and 1')
        if any(body == body_id for body, _, _, _ in self.reaction_heat_links):
            raise ValueError('duplicate reaction heat link for body')
        self.reaction_heat_links.append((body_id, field_id, indices, float(fraction)))

    def link_surface_exchange(self, body_id, flow_id, origin_xyz,
                              oxygen_flux_mol_m2_s, release_rate_per_s=None,
                              product_species=('CO2','H2O'), heat_field_id=None,
                              heat_fraction=0.):
        """Bind a moving voxel body's exposed faces to a local closed MAC grid.

        Cell assignment uses the current voxel face midpoint at every step.
        The oxygen influx cap is exposed face area [m2] * specified flux
        [mol/m2/s] * dt. This is a *user-supplied* phenomenological rate, NOT
        a calibrated reaction-diffusion or heat-transfer boundary layer.
        Gas release follows a time-invariant first-order emission rate when
        supplied, or releases the entire available product inventory if None.
        An optional aligned heat field receives a fixed fraction of reaction
        heat, weighted by exposed area of each participating MAC cell.
        """
        if body_id not in self.reactive_objects or body_id not in self.world.geometry or body_id not in self.thermal:
            raise ValueError('surface exchange requires a reactive voxel body with thermal node')
        if flow_id not in self.fluid_fields or flow_id not in self.gas_fields:
            raise ValueError('unknown surface MAC/gas flow')
        if any(link.body_id == body_id for link in self.surface_exchange_links):
            raise ValueError('duplicate surface exchange')
        if (any(body == body_id for body, *_ in self.gas_source_links)
            or any(body == body_id for body, *_ in self.oxygen_links)
            or any(body == body_id for body, *_ in self.reaction_heat_links)):
            raise ValueError('surface exchange cannot share a body with fixed-cell links')
        try:
            origin = tuple(float(v) for v in origin_xyz)
        except (TypeError, ValueError) as exc:
            raise ValueError('origin requires three finite coordinates') from exc
        if len(origin) != 3 or not all(math.isfinite(v) for v in origin):
            raise ValueError('origin requires three finite coordinates')
        flux = float(oxygen_flux_mol_m2_s)
        if not math.isfinite(flux) or flux < 0:
            raise ValueError('surface oxygen flux must be finite and nonnegative')
        if release_rate_per_s is not None:
            rate = float(release_rate_per_s)
            if not math.isfinite(rate) or rate < 0:
                raise ValueError('gas emission rate must be finite and nonnegative')
        else:
            rate = None
        species = tuple(product_species)
        if len(species) != len(set(species)) or any(s not in GASEOUS for s in species):
            raise ValueError('invalid surface gas species')
        hf = None if heat_field_id is None else str(heat_field_id)
        fraction = float(heat_fraction)
        if not math.isfinite(fraction) or not 0 <= fraction <= 1:
            raise ValueError('reaction heat fraction must be between 0 and 1')
        if hf is None and fraction != 0:
            raise ValueError('heat field is required for nonzero heat fraction')
        if hf is not None:
            if hf not in self.heat_fields:
                raise ValueError('unknown heat field')
            grid = self.heat_fields[hf]
            flow = self.fluid_fields[flow_id]
            if grid.temperature.shape != flow.shape or not math.isclose(grid.dx, flow.dx, rel_tol=1e-12):
                raise ValueError('surface heat field must share aligned MAC grid shape and pitch')
        link = SurfaceExchangeLink(body_id, flow_id, origin, flux, rate, species, hf, fraction)
        self.surface_exchange_links.append(link)
        return link

    def link_mixture_thermal_transport(self, flow_id, heat_field_id,
                                        carrier_capacity_j_m3_k,
                                        species_cv_j_mol_k=None):
        """Opt into composition-dependent *sensible* energy transport.

        carrier_capacity is the uniform, untracked background contribution
        [J/(m³ K)]; chemical gas species add their own molar cv. Existing
        temperature is retained at registration, defining the initial state.
        Later chemical source/sink enthalpy is reported as a boundary term.
        """
        if flow_id not in self.fluid_fields or flow_id not in self.gas_fields or heat_field_id not in self.heat_fields:
            raise ValueError('mixture transport requires registered gas/flow/heat fields')
        flow, gas, heat = self.fluid_fields[flow_id], self.gas_fields[flow_id], self.heat_fields[heat_field_id]
        if flow.shape != gas.shape or flow.shape != heat.temperature.shape or not math.isclose(flow.dx, heat.dx, rel_tol=1e-12) or not math.isclose(flow.dx, gas.dx, rel_tol=1e-12):
            raise ValueError('mixture thermal fields must have aligned grids')
        if any(link.flow_id == flow_id or link.heat_field_id == heat_field_id for link in self.mixture_thermal_links):
            raise ValueError('duplicate mixture thermal link')
        if any(fid == flow_id or hid == heat_field_id for fid, hid in self.gas_heat_links):
            raise ValueError('mixture and constant-capacity heat transport are mutually exclusive')
        link = MixtureThermalLink(flow_id,heat_field_id,carrier_capacity_j_m3_k,
                                  MOLAR_CV_J_MOL_K if species_cv_j_mol_k is None else species_cv_j_mol_k)
        new_cp = mixture_capacity_density(gas,link)/heat.density
        if not np.all(np.isfinite(new_cp)) or np.any(new_cp <= 0):
            raise ValueError('invalid mixture thermal capacity')
        heat.cp[:] = new_cp
        self.mixture_thermal_links.append(link)
        return link

    def link_gas_heat_advection(self, flow_id, heat_field_id):
        """One-way, constant-volumetric-capacity sensible heat transport."""
        if flow_id not in self.fluid_fields or heat_field_id not in self.heat_fields:
            raise ValueError('unknown MAC/heat field')
        if any(link.flow_id == flow_id or link.heat_field_id == heat_field_id for link in self.mixture_thermal_links):
            raise ValueError('mixture and constant-capacity heat transport are mutually exclusive')
        flow, heat = self.fluid_fields[flow_id], self.heat_fields[heat_field_id]
        if heat.temperature.shape != flow.shape or not math.isclose(heat.dx, flow.dx, rel_tol=1e-12):
            raise ValueError('heat advection requires aligned MAC grid')
        cap = heat.density * heat.cp
        if not np.allclose(cap, cap.flat[0], atol=0., rtol=1e-12):
            raise ValueError('heat advection requires uniform volumetric heat capacity')
        if any(fid == heat_field_id for _,fid in self.gas_heat_links):
            raise ValueError('duplicate heat advection field')
        self.gas_heat_links.append((flow_id, heat_field_id))

    def link_thermal_buoyancy(self, flow_id, heat_field_id, reference_k=300.,
                              thermal_expansion_per_k=None):
        """Opt-in Boussinesq temperature -> MAC force -> pressure projection."""
        if flow_id not in self.fluid_fields or heat_field_id not in self.heat_fields:
            raise ValueError('unknown buoyancy MAC/heat field')
        flow, heat = self.fluid_fields[flow_id], self.heat_fields[heat_field_id]
        if heat.temperature.shape != flow.shape or not math.isclose(heat.dx, flow.dx, rel_tol=1e-12):
            raise ValueError('buoyancy requires aligned MAC grid')
        reference = float(reference_k)
        if not math.isfinite(reference) or reference <= 0:
            raise ValueError('invalid buoyancy reference temperature')
        beta = 1./reference if thermal_expansion_per_k is None else float(thermal_expansion_per_k)
        if not math.isfinite(beta) or beta < 0:
            raise ValueError('invalid buoyancy expansion')
        if any(fid == flow_id for fid, *_ in self.thermal_buoyancy_links):
            raise ValueError('duplicate buoyancy flow link')
        self.thermal_buoyancy_links.append((flow_id,heat_field_id,reference,beta))

    def link_reactive_sensible_energy(self, body_id, flow_id):
        """Opt-in matched parcel/grid sensible-energy ownership for surface chemistry.

        Requires an existing surface exchange and composition-aware mixture heat
        link. Only the *tracked* parcel condensed matter and gas species and the
        selected MAC heat field are covered; an independent opt-in reference
        potential and PhaseWater reservoir can extend the energy ledger.
        """
        surface = next((s for s in self.surface_exchange_links if s.body_id == body_id), None)
        mixture = next((m for m in self.mixture_thermal_links if m.flow_id == flow_id), None)
        if surface is None or mixture is None or surface.flow_id != flow_id or surface.heat_field_id != mixture.heat_field_id:
            raise ValueError('reactive sensible link requires matching surface, gas, and mixture heat field')
        if body_id not in self.reactive_objects or body_id not in self.thermal:
            raise ValueError('reactive sensible link requires live parcel and thermal node')
        if any(s.body_id == body_id for s in self.reactive_sensible_links):
            raise ValueError('duplicate reactive sensible energy link')
        if any(s.flow_id == flow_id and s.heat_field_id != mixture.heat_field_id for s in self.reactive_sensible_links):
            raise ValueError('conflicting reactive sensible field')
        parcel_capacity_j_k(self.reactive_objects[body_id], self.thermal[body_id].heat_capacity, mixture)
        link = ReactiveSensibleLink(body_id,flow_id,mixture.heat_field_id)
        self.reactive_sensible_links.append(link)
        return link

    def enable_reactive_reference_energy(self):
        """Opt into the fitted chemical reference ledger for this reactor.

        Existing reaction heat is an internal chemical-to-sensible conversion;
        this adds no heat source, only compatibility checks and diagnostics.
        """
        if not self.reactive_sensible_links and not self.retired_reactive_energy:
            raise ValueError('reference energy requires an active or retired reactive owner')
        validate_reference_reactions(self.reactor.reactions)
        self.reference_energy_enabled=True

    def register_phase_water(self, name, water:PhaseWater):
        if not isinstance(name,str) or not name or name in self.phase_water:
            raise ValueError('invalid or duplicate phase water name')
        if not isinstance(water,PhaseWater) or not math.isfinite(water.mass) or water.mass<=0 or not math.isfinite(water.enthalpy_j) or not math.isfinite(water.temp_k) or water.temp_k<=0:
            raise ValueError('invalid phase water reservoir')
        self.phase_water[name]=water
        return water

    def link_phase_water(self, body_id, water_id, conductance_w_k):
        """Connect a lumped body to a single fusion enthalpy reservoir."""
        g=float(conductance_w_k)
        if body_id not in self.thermal or water_id not in self.phase_water:
            raise ValueError('missing phase-water body or reservoir')
        if not math.isfinite(g) or g<0:
            raise ValueError('invalid phase conductance')
        if (any(water_id==wid for _,wid,_ in self.phase_water_links)
            or any(water_id in record.phase_water_ids
                   for record in self.retired_reactive_energy.values())):
            raise ValueError('phase-water reservoir already linked or retained')
        self.phase_water_links.append((body_id,water_id,g))

    def _phase_water_step(self,dt):
        for body_id,water_id,g in self.phase_water_links:
            node=self.thermal[body_id]
            reactive=next((lk for lk in self.reactive_sensible_links if lk.body_id==body_id),None)
            cap=None
            if reactive is not None:
                mixture=next(m for m in self.mixture_thermal_links if m.flow_id==reactive.flow_id)
                cap=parcel_capacity_j_k(self.reactive_objects[body_id],node.heat_capacity,mixture)
            moved=exchange_phase_water(node,self.phase_water[water_id],g,dt,body_capacity_j_k=cap)
            self.diagnostics.phase_water_transfer_j+=moved
            if body_id in self.world.mechanics.bodies:
                self.world.mechanics.bodies[body_id].temperature=node.temp_k

    def tracked_reactive_reference_energy_j(self):
        """Chemical reference potential of linked reactive parcels and fields."""
        if not self.reference_energy_enabled:
            raise ValueError('reference energy ledger is not enabled')
        bodies={link.body_id for link in self.reactive_sensible_links}
        bodies.update(self.retired_reactive_energy)
        flows={link.flow_id for link in self.reactive_sensible_links}
        flows.update(record.flow_id for record in self.retired_reactive_energy.values())
        return (sum(chemical_energy_parcel(self.reactive_objects[b]) for b in bodies)
                +sum(chemical_energy_gas_field(self.gas_fields[f]) for f in flows))

    def tracked_reactive_thermochemical_energy_j(self):
        """Sensible + chemical reference + attached fusion enthalpy, J.

        PhaseWater uses a 273.15 K ice reference, unlike 0 K sensible energy.
        This additive reference difference does not affect conservation.
        Untracked matter, external baths and pressure work are excluded.
        """
        result=(self.tracked_reactive_sensible_energy_j()
                +self.tracked_reactive_reference_energy_j())
        bodies={link.body_id for link in self.reactive_sensible_links}
        tracked_water={wid for body,wid,_ in self.phase_water_links if body in bodies}
        for record in self.retired_reactive_energy.values():
            tracked_water.update(record.phase_water_ids)
        return result+sum(self.phase_water[wid].enthalpy_j for wid in tracked_water)

    def reactive_energy_breakdown(self):
        """Inspect each explicitly tracked contribution without double counting.

        Only opt-in reactive parcels, retained inert parcels, their aligned
        closed gas/heat fields, and their linked water fusion reservoirs are
        included. Ambient losses and other world entities are not tracked.
        """
        if not self.reference_energy_enabled:
            raise ValueError('chemical reference energy is not enabled')
        active={link.body_id for link in self.reactive_sensible_links}
        retired=set(self.retired_reactive_energy)
        flows={link.flow_id for link in self.reactive_sensible_links}
        flows.update(record.flow_id for record in self.retired_reactive_energy.values())
        heat_ids={link.heat_field_id for link in self.reactive_sensible_links}
        heat_ids.update(record.heat_field_id for record in self.retired_reactive_energy.values())
        active_sensible=0.
        for body in active:
            link=next(link for link in self.reactive_sensible_links if link.body_id==body)
            mixture=next(m for m in self.mixture_thermal_links if m.flow_id==link.flow_id)
            node=self.thermal[body]
            active_sensible+=parcel_capacity_j_k(
                self.reactive_objects[body],node.heat_capacity,mixture)*node.temp_k
        retired_sensible=sum(r.sensible_j for r in self.retired_reactive_energy.values())
        field_sensible=sum(self.heat_fields[h].energy_j for h in heat_ids)
        parcel_reference=sum(chemical_energy_parcel(self.reactive_objects[b])
                             for b in active|retired)
        field_reference=sum(chemical_energy_gas_field(self.gas_fields[f]) for f in flows)
        waters={wid for b,wid,_ in self.phase_water_links if b in active}
        for record in self.retired_reactive_energy.values():
            waters.update(record.phase_water_ids)
        fusion=sum(self.phase_water[wid].enthalpy_j for wid in waters)
        return dict(active_sensible_j=active_sensible,
                    retired_sensible_j=retired_sensible,
                    field_sensible_j=field_sensible,
                    parcel_reference_j=parcel_reference,
                    field_reference_j=field_reference,
                    fusion_enthalpy_j=fusion,
                    total_j=active_sensible+retired_sensible+field_sensible+
                            parcel_reference+field_reference+fusion,
                    active_body_ids=sorted(active),retired_body_ids=sorted(retired),
                    tracked_flow_ids=sorted(flows),tracked_fusion_ids=sorted(waters))

    def _linked_reactive_sensible_step(self, body_id, surface_link, areas, dt, mixture_link):
        """Closed sensible-energy transfer during one chemical reaction step."""
        parcel = self.reactive_objects[body_id]
        node = self.thermal[body_id]
        gas = self.gas_fields[surface_link.flow_id]
        heat = self.heat_fields[mixture_link.heat_field_id]
        # Fail before any withdrawal when external code has changed gas
        # concentrations without synchronizing the composition-aware heat grid.
        expected = mixture_capacity_density(gas,mixture_link)
        if not np.allclose(heat.density*heat.cp,expected,atol=1e-9,rtol=1e-9):
            raise ValueError('linked gas/heat capacity is out of sync')
        grid_before = heat.energy_j
        own_before = parcel_capacity_j_k(parcel,node.heat_capacity,mixture_link)*node.temp_k
        own_energy = own_before
        taken = []
        in_j = out_j = 0.
        # Withdraw O2 from each currently exposed surface cell, carrying its
        # actual local sensible energy into the thermally equilibrated parcel.
        for cell, area in areas.items():
            if surface_link.oxygen_flux_mol_m2_s == 0:
                continue
            amount, joules = transfer_gas_sensible(gas,heat,mixture_link,'O2',cell,
                -surface_link.oxygen_flux_mol_m2_s*area*dt)
            if amount:
                take = -amount
                taken.append((cell,take))
                parcel.gas.moles['O2'] = parcel.gas.moles.get('O2',0.)+take
                own_energy -= joules
                in_j -= joules
                self.diagnostics.oxygen_uptake_mol += take
                self.diagnostics.surface_oxygen_uptake_mol += take
        # Thermalize gas drawn from the grid with the lumped body before reaction.
        node.temp_k = own_energy / parcel_capacity_j_k(parcel,node.heat_capacity,mixture_link)
        if not math.isfinite(node.temp_k) or node.temp_k <= 0:
            raise FloatingPointError('invalid equilibrated reactive temperature')
        reference_before = chemical_energy_parcel(parcel) if self.reference_energy_enabled else 0.
        events = parcel.step(node.temp_k,dt,self.reactor)
        heat_source = sum(e.energy_j for e in events)
        if self.reference_energy_enabled:
            potential_drop=reference_before-chemical_energy_parcel(parcel)
            residual=potential_drop-heat_source
            if not math.isclose(potential_drop,heat_source,abs_tol=1e-7,rel_tol=1e-10):
                raise ArithmeticError('reaction heat disagrees with chemical reference potential')
            self.diagnostics.reference_reaction_conversion_error_j+=residual
        self.diagnostics.chemical_events += len(events)
        self.diagnostics.reaction_heat_j += heat_source
        to_grid_heat = heat_source * surface_link.heat_fraction if areas else 0.
        own_energy += heat_source - to_grid_heat
        node.temp_k = own_energy / parcel_capacity_j_k(parcel,node.heat_capacity,mixture_link)
        if not math.isfinite(node.temp_k) or node.temp_k <= 0:
            raise FloatingPointError('invalid reacted parcel temperature')
        if to_grid_heat:
            total_area = sum(areas.values())
            for cell,area in areas.items():
                heat.add_cell_heat_j(cell,to_grid_heat*area/total_area)
            self.diagnostics.reaction_heat_to_field_j += to_grid_heat
        # Return unused O2 with the parcel's post-reaction temperature; this
        # can transfer sensible heat between the gas and the body without
        # creating or destroying it.
        if taken:
            total = sum(amount for _,amount in taken)
            returned = min(total,parcel.gas.moles.get('O2',0.))
            for cell,amount in taken:
                quantity = returned * amount / total
                if quantity:
                    moved,joules = transfer_gas_sensible(gas,heat,mixture_link,'O2',cell,
                                                         quantity,source_temperature_k=node.temp_k)
                    own_energy -= joules
                    out_j += joules
            parcel.gas.moles['O2'] = max(0.,parcel.gas.moles.get('O2',0.)-returned)
            self.diagnostics.oxygen_consumed_from_field_mol += total - returned
        if areas:
            total_area = sum(areas.values())
            fraction = release_fraction(surface_link.release_rate_per_s,dt)
            for species in surface_link.product_species:
                amount = parcel.gas.moles.get(species,0.) * fraction
                if amount <= 0:
                    continue
                for cell,area in areas.items():
                    moved,joules = transfer_gas_sensible(gas,heat,mixture_link,species,cell,
                        amount*area/total_area,source_temperature_k=node.temp_k)
                    own_energy -= joules
                    out_j += joules
                parcel.gas.moles[species] = max(0.,parcel.gas.moles[species]-amount)
                self.diagnostics.gas_moles_released += amount
        final_capacity = parcel_capacity_j_k(parcel,node.heat_capacity,mixture_link,allow_empty=True)
        if final_capacity == 0:
            # The final gas parcel can be emitted after the last solid has
            # reacted. The old body's remaining heat has no material owner:
            # transfer it to its exposed heat cells before retiring the body.
            if not areas or not math.isfinite(own_energy) or own_energy < -1e-7:
                raise FloatingPointError('empty parcel has no valid energy sink')
            stranded = max(0., own_energy)
            area_sum = sum(areas.values())
            for cell,area in areas.items():
                heat.add_cell_heat_j(cell,stranded*area/area_sum)
            out_j += stranded
            own_energy = 0.
            # Retiring a zero-capacity parcel needs no fictitious temperature.
        else:
            node.temp_k = own_energy / final_capacity
            if not math.isfinite(node.temp_k) or node.temp_k <= 0:
                raise FloatingPointError('reactive parcel energy transfer depleted all sensible energy')
        residual = (final_capacity*node.temp_k + heat.energy_j) - (
            own_before + grid_before + heat_source)
        self.diagnostics.reactive_sensible_from_grid_j += in_j
        self.diagnostics.reactive_sensible_into_grid_j += out_j
        self.diagnostics.reactive_sensible_energy_residual_j += residual
        return events

    def _buoyancy_step(self, dt):
        for flow_id, heat_id, reference, beta in self.thermal_buoyancy_links:
            vertical_speed = self.fluid_fields[flow_id].apply_boussinesq_buoyancy(
                self.heat_fields[heat_id].temperature, dt, reference, beta)
            self.diagnostics.max_buoyancy_vertical_velocity_m_s = max(
                self.diagnostics.max_buoyancy_vertical_velocity_m_s, vertical_speed)

    def _surface_areas(self, body_id, link):
        body = self.world.mechanics.bodies[body_id]
        flow = self.fluid_fields[link.flow_id]
        return exposed_face_area_by_cell(body, self.world.geometry[body_id],
                                         flow.shape, flow.dx, link.origin_xyz)

    def _take_surface_oxygen(self, body_id, link, areas, dt):
        if not areas or link.oxygen_flux_mol_m2_s == 0:
            return []
        field = self.gas_fields[link.flow_id]
        withdrawals = []
        for cell, area in sorted(areas.items()):
            taken = field.withdraw('O2', cell, link.oxygen_flux_mol_m2_s * area * dt)
            if taken:
                withdrawals.append((cell, taken))
                self.reactive_objects[body_id].gas.moles['O2'] = (
                    self.reactive_objects[body_id].gas.moles.get('O2', 0.) + taken)
                self.diagnostics.oxygen_uptake_mol += taken
                self.diagnostics.surface_oxygen_uptake_mol += taken
        return withdrawals

    def _return_surface_oxygen(self, body_id, link, withdrawals):
        if not withdrawals:
            return
        parcel = self.reactive_objects[body_id]
        total = sum(q for _, q in withdrawals)
        available = parcel.gas.moles.get('O2', 0.)
        returned = min(total, available)
        for cell, amount in withdrawals:
            self.gas_fields[link.flow_id].deposit('O2', cell, returned * amount / total)
        parcel.gas.moles['O2'] = max(0., available - returned)
        self.diagnostics.oxygen_consumed_from_field_mol += total - returned

    def _apply_surface_heat(self, body_id, link, areas, joules):
        transferred = 0.
        if link.heat_field_id is not None and areas:
            transferred = joules * link.heat_fraction
            total = sum(areas.values())
            for cell, area in areas.items():
                self.heat_fields[link.heat_field_id].add_cell_heat_j(cell, transferred * area / total)
            self.diagnostics.reaction_heat_to_field_j += transferred
        remaining = joules - transferred
        if remaining:
            self.thermal[body_id].add_energy(remaining)

    def _release_surface_gas(self, body_id, link, areas, dt):
        if not areas:
            return
        parcel = self.reactive_objects[body_id]
        field = self.gas_fields[link.flow_id]
        total_area = sum(areas.values())
        fraction = release_fraction(link.release_rate_per_s, dt)
        for species in link.product_species:
            amount = parcel.gas.moles.get(species, 0.) * fraction
            if amount <= 0:
                continue
            for cell, area in areas.items():
                field.deposit(species, cell, amount * area / total_area)
            parcel.gas.moles[species] = max(0., parcel.gas.moles[species] - amount)
            self.diagnostics.gas_moles_released += amount

    def _gas_heat_step(self, dt):
        for link in self.mixture_thermal_links:
            n, exchange_j = transport_mixture_heat(
                self.gas_fields[link.flow_id], self.heat_fields[link.heat_field_id],
                self.fluid_fields[link.flow_id], link, dt)
            self.diagnostics.mixture_thermal_substeps += n
            self.diagnostics.species_exchange_sensible_enthalpy_j += exchange_j
        for flow_id, heat_field_id in self.gas_heat_links:
            self.diagnostics.gas_heat_advection_substeps += (
                self.heat_fields[heat_field_id].advect_sensible_heat(self.fluid_fields[flow_id], dt))

    def _take_oxygen(self, body_id, dt):
        for body, fluid, cell, rate in self.oxygen_links:
            if body != body_id:
                continue
            taken = self.gas_fields[fluid].withdraw('O2', cell, rate * dt)
            if taken:
                parcel = self.reactive_objects[body_id]
                parcel.gas.moles['O2'] = parcel.gas.moles.get('O2', 0.) + taken
                self.diagnostics.oxygen_uptake_mol += taken
            return (fluid, cell, taken)
        return None

    def _return_unused_oxygen(self, body_id, withdrawal):
        if withdrawal is None:
            return
        fluid, cell, taken = withdrawal
        if not taken:
            return
        parcel = self.reactive_objects[body_id]
        leftover = parcel.gas.moles.get('O2', 0.)
        returned = min(taken, leftover)
        parcel.gas.moles['O2'] = max(0., leftover - returned)
        if returned:
            self.gas_fields[fluid].deposit('O2', cell, returned)
        self.diagnostics.oxygen_consumed_from_field_mol += taken - returned

    def _apply_reaction_heat(self, body_id, joules):
        remainder = joules
        for body, field_id, cell, fraction in self.reaction_heat_links:
            if body != body_id:
                continue
            transferred = joules * fraction
            if transferred:
                self.heat_fields[field_id].add_cell_heat_j(cell, transferred)
                self.diagnostics.reaction_heat_to_field_j += transferred
            remainder -= transferred
            break
        if remainder:
            self.thermal[body_id].add_energy(remainder)

    def release_retired_gas(self, body_id, cell, species=None, fraction=1., *,
                            source_temperature_k=None):
        """Explicitly relocate a retired solid's gas to its linked 3D gas/heat cell.

        This is a conservative *ownership transfer*, not a new reaction, a
        transport front, or a pressure/volume equation of state. The source
        parcel has no live rigid body: the caller chooses a spatial cell.
        Its sensible energy leaves the retained owner's ledger and enters the
        mixture heat cell at the original source temperature. Chemical reference
        potential is carried by the moved species; fusion reservoirs stay owned.
        Older (v9) snapshots without a stored temperature need an explicitly
        supplied `source_temperature_k`, since energy alone doesn't identify T
        when the retired solid's heat capacity is no longer known.

        All inputs and the resulting cell state are checked before modification.
        Returns a machine-readable record of the actual transfer.
        """
        if body_id not in self.retired_reactive_energy:
            raise ValueError('retired gas transfer requires a retired energy owner')
        record = self.retired_reactive_energy[body_id]
        parcel = self.reactive_objects[body_id]
        if body_id in self.world.mechanics.bodies or body_id in self.thermal:
            raise ValueError('retired owner unexpectedly has a live body')
        frac = float(fraction)
        if not math.isfinite(frac) or not 0. <= frac <= 1.:
            raise ValueError('release fraction must be finite and in [0, 1]')
        if species is None:
            selected = tuple(name for name, amount in parcel.gas.moles.items() if amount > 0)
        elif isinstance(species, str):
            selected = (species,)
        else:
            try:
                selected = tuple(species)
            except TypeError as exc:
                raise ValueError('species must be gas name(s)') from exc
        if not selected or len(set(selected)) != len(selected) or any(name not in GASEOUS for name in selected):
            raise ValueError('release requires unique supported gaseous species')
        gas = self.gas_fields[record.flow_id]
        heat = self.heat_fields[record.heat_field_id]
        mixture = next(m for m in self.mixture_thermal_links
                       if m.flow_id == record.flow_id and m.heat_field_id == record.heat_field_id)
        pos = gas._valid_cell(cell)
        if heat.temperature.shape != gas.shape or not math.isclose(heat.dx, gas.dx, rel_tol=1e-12):
            raise ValueError('retired gas and heat grid misaligned')
        # Do not transfer into a heat grid whose composition has changed behind
        # the mixture link's back; an invalid request leaves inventories intact.
        from .mixture_thermal import mixture_capacity_density
        expected = mixture_capacity_density(gas, mixture)
        if not np.allclose(heat.density * heat.cp, expected, atol=1e-9, rtol=1e-9):
            raise ValueError('gas and heat capacities are not synchronized')
        t_source = record.temperature_k if source_temperature_k is None else float(source_temperature_k)
        if record.temperature_k is not None and source_temperature_k is not None and not math.isclose(
                float(source_temperature_k), record.temperature_k, rel_tol=1e-12):
            raise ValueError('retired source temperature cannot be overridden')
        if t_source is None or not math.isfinite(t_source) or t_source <= 0:
            raise ValueError('legacy retired snapshot requires a positive source_temperature_k')
        quantities = {}
        for name in selected:
            amount = float(parcel.gas.moles.get(name, 0.))
            if not math.isfinite(amount) or amount < 0:
                raise ValueError('invalid gas parcel inventory')
            transfer = amount * frac
            if not math.isfinite(transfer):
                raise ValueError('nonfinite gas transfer')
            if transfer > 0:
                quantities[name] = transfer
        if not quantities:
            return dict(body_id=body_id, flow_id=record.flow_id, cell=list(pos),
                        species_moles={}, sensible_to_field_j=0.,
                        reference_to_field_j=0., source_temperature_k=t_source,
                        stranded_heat_j=0.)
        capacity_delta = sum(q * mixture.species_cv_j_mol_k[name]
                             for name, q in quantities.items())
        outgoing_j = capacity_delta * t_source
        old_capacity = float(heat.capacity[pos])
        old_temp = float(heat.temperature[pos])
        remaining_j = record.sensible_j - outgoing_j
        if (not math.isfinite(outgoing_j) or not math.isfinite(remaining_j) or
                remaining_j < -1e-8 or not math.isfinite(old_capacity) or
                old_capacity <= 0 or not math.isfinite(old_temp) or old_temp <= 0):
            raise ValueError('retired sensible energy cannot support requested transfer')
        # When all gas and condensed matter truly vanish, any tiny accumulated
        # sensible residual no longer has a material owner. Move it to the cell.
        last_gas = all(parcel.gas.moles.get(name, 0.) - quantities.get(name, 0.) <= 1e-15
                       for name in parcel.gas.moles)
        leftover_heat = max(0., remaining_j) if last_gas and parcel.condensed.mass_kg == 0 else 0.
        to_field_j = outgoing_j + leftover_heat
        new_capacity = old_capacity + capacity_delta
        new_temp = (old_capacity * old_temp + to_field_j) / new_capacity
        if not math.isfinite(new_temp) or new_temp <= 0 or not math.isfinite(new_capacity):
            raise ValueError('invalid destination thermal state')
        for name, amount in quantities.items():
            concentration = float(gas.concentrations[name][pos]) if name in gas.concentrations else 0.
            if not math.isfinite(concentration + amount / gas.cell_volume_m3):
                raise ValueError('gas deposit would overflow destination concentration')
        # Commit only after every precondition and candidate value was checked.
        for name, amount in quantities.items():
            gas.deposit(name, pos, amount)
            parcel.gas.moles[name] = max(0., parcel.gas.moles[name] - amount)
        heat.cp[pos] = new_capacity / (float(heat.density[pos]) * gas.cell_volume_m3)
        heat.temperature[pos] = new_temp
        self.retired_reactive_energy[body_id] = replace(
            record, sensible_j=max(0., remaining_j - leftover_heat),
            temperature_k=t_source)
        reference_j = sum(q * CHEMICAL_POTENTIAL_J_MOL[name]
                          for name, q in quantities.items())
        self.diagnostics.retired_gas_moles_released += sum(quantities.values())
        self.diagnostics.retired_gas_sensible_to_field_j += to_field_j
        self.diagnostics.retired_gas_reference_to_field_j += reference_j
        return dict(body_id=body_id, flow_id=record.flow_id, cell=list(pos),
                    species_moles=quantities, sensible_to_field_j=to_field_j,
                    reference_to_field_j=reference_j,
                    source_temperature_k=t_source, stranded_heat_j=leftover_heat)

    def tracked_reactive_sensible_energy_j(self):
        """Sensible energy of opt-in reactive parcels and linked MAC heat fields.

        Each grid is counted once even when multiple bodies share it. This is a
        *subsystem* total; chemical formation energy, unlinked matter and
        exchanges with the ambient/other subsystems are not included.
        """
        total = 0.
        grids = set()
        for link in self.reactive_sensible_links:
            node=self.thermal[link.body_id]
            mixture=next(m for m in self.mixture_thermal_links if m.flow_id==link.flow_id)
            total += parcel_capacity_j_k(self.reactive_objects[link.body_id],node.heat_capacity,mixture)*node.temp_k
            grids.add(link.heat_field_id)
        total += sum(record.sensible_j for record in self.retired_reactive_energy.values())
        grids.update(record.heat_field_id for record in self.retired_reactive_energy.values())
        total += sum(self.heat_fields[heat_id].energy_j for heat_id in grids)
        return total

    def tracked_reactive_mass_kg(self):
        """Inventory in reactive parcels plus their spatially released gas.

        World.mixture and unrelated physical matter are not in this subtotal.
        """
        return sum(x.total_mass() for x in self.reactive_objects.values())+sum(x.total_mass_kg for x in self.gas_fields.values())

    def tracked_reactive_elements(self):
        result={}
        for parcel in self.reactive_objects.values():
            for element,amount in parcel.total_elements().items():
                result[element]=result.get(element,0.)+amount
        for field in self.gas_fields.values():
            for element,amount in field.elemental_moles().items():
                result[element]=result.get(element,0.)+amount
        return result

    def _release_gas(self,body_id):
        parcel=self.reactive_objects[body_id]
        for source,fluid_id,cell,species,fraction in self.gas_source_links:
            if source!=body_id:continue
            field=self.gas_fields[fluid_id]
            for name in species:
                amount=parcel.gas.moles.get(name,0.)*fraction
                if amount<=0:continue
                field.deposit(name,cell,amount)
                parcel.gas.moles[name]-=amount
                self.diagnostics.gas_moles_released+=amount

    def _gas_transport_step(self,dt):
        combined={link.flow_id for link in self.mixture_thermal_links}
        for fluid_id,field in self.gas_fields.items():
            if fluid_id not in combined:
                self.diagnostics.gas_transport_substeps+=field.step(self.fluid_fields[fluid_id],dt)

    def link_heat_field(self,body_id,field_id,cell,conductance_w_k):
        """Thermally couple a lumped body to a local finite-volume cell.
        The pair exchange is exact for constant heat capacities and is energy
        conservative, even when dt differs from the grid's internal substeps.
        """
        if body_id not in self.thermal or field_id not in self.heat_fields:
            raise ValueError('unregistered body or heat field')
        cell=tuple(map(int,cell))
        if len(cell)!=3 or any(i<0 or i>=n for i,n in zip(cell,self.heat_fields[field_id].temperature.shape)):
            raise ValueError('invalid field cell')
        if conductance_w_k<0:raise ValueError('negative conductance')
        self.heat_field_links.append((body_id,field_id,cell,float(conductance_w_k)))

    def _field_step(self,dt):
        from math import exp
        for f in self.heat_fields.values():f.step(dt)
        for body_id,field_id,cell,g in self.heat_field_links:
            body=self.thermal[body_id]
            grid=self.heat_fields[field_id]
            c1=body.mass*body.heat_capacity
            c2=float(grid.capacity[cell]); t1=body.temp_k;t2=float(grid.temperature[cell])
            q=(t1-t2)*(1.-exp(-g*(1./c1+1./c2)*dt))/(1./c1+1./c2)
            body.add_energy(-q)
            grid.temperature[cell]+=q/c2
            self.world.mechanics.bodies[body_id].temperature=body.temp_k
        # Incompressibility projection is only part of CFD, not a complete fluid
        # timestep.  Velocity forcing/advection can be provided by a future
        # dedicated local CFD solver or externally coupled participant.
        for f in self.fluid_fields.values():f.project(dt)

    def _thermal_step(self,dt):
        for a,b,g in self.thermal_edges:
            aa,bb=self.thermal[a],self.thermal[b]
            prior=aa.energy_j
            conduct(aa,bb,g,dt)
            self.diagnostics.conduction_heat_j+=abs(aa.energy_j-prior)
        for key,t in self.thermal.items():
            if t.mass<=0:continue
            convection(t,self.ambient_k,5.,dt)
            radiate(t,self.ambient_k,dt)
            self.world.mechanics.bodies[key].temperature=t.temp_k
    def _chemical_step(self,dt):
        for key,parcel in list(self.reactive_objects.items()):
            if key not in self.world.mechanics.bodies:continue
            t=self.thermal[key]
            old_mass=parcel.condensed.mass_kg
            surface_link = next((link for link in self.surface_exchange_links if link.body_id == key), None)
            surface_areas = self._surface_areas(key, surface_link) if surface_link is not None else {}
            if surface_areas:
                self.diagnostics.surface_exposed_area_m2 += sum(surface_areas.values())
            energy_link = next((link for link in self.reactive_sensible_links if link.body_id == key),None)
            if energy_link is not None:
                mixture_link = next(link for link in self.mixture_thermal_links
                                    if link.flow_id == energy_link.flow_id)
                self._linked_reactive_sensible_step(key,surface_link,surface_areas,dt,mixture_link)
            else:
                surface_withdrawals = (self._take_surface_oxygen(key, surface_link, surface_areas, dt)
                                       if surface_link is not None else [])
                withdrawal=self._take_oxygen(key,dt)
                events=parcel.step(t.temp_k,dt,self.reactor)
                self._return_unused_oxygen(key,withdrawal)
                if surface_link is not None:
                    self._return_surface_oxygen(key, surface_link, surface_withdrawals)
                q=sum(e.energy_j for e in events)
                self.diagnostics.chemical_events+=len(events)
                self.diagnostics.reaction_heat_j+=q
                if q:
                    if surface_link is None:
                        self._apply_reaction_heat(key,q)
                    else:
                        self._apply_surface_heat(key, surface_link, surface_areas, q)
                if surface_link is None:
                    self._release_gas(key)
                else:
                    self._release_surface_gas(key, surface_link, surface_areas, dt)
            b=self.world.mechanics.bodies[key]
            if key in self.world.geometry:
                solid=self.world.geometry[key]
                parcel.adapt_solid_geometry(solid,old_mass)
                if solid.occupied and parcel.condensed.mass_kg>1e-12:
                    self.world.refresh_body_geometry(key)
                else:
                    b.mass=max(1e-12,parcel.condensed.mass_kg)
            else:
                b.mass=max(1e-12,parcel.condensed.mass_kg)
            t.mass=b.mass
            if parcel.condensed.mass_kg<=1e-12:
                # The rigid body disappears, NOT its remaining chemical inventory
                # or thermodynamic energy. Preserve those owners before deleting
                # their live thermal/phase interfaces.
                live_link=next((link for link in self.reactive_sensible_links
                                if link.body_id==key),None)
                if live_link is not None:
                    mixture=next(link for link in self.mixture_thermal_links
                                 if link.flow_id==live_link.flow_id)
                    capacity=parcel_capacity_j_k(parcel,t.heat_capacity,mixture,allow_empty=True)
                    water_ids=tuple(wid for body,wid,_ in self.phase_water_links if body==key)
                    self.retired_reactive_energy[key]=RetiredReactiveEnergy(
                        live_link.flow_id,live_link.heat_field_id,
                        capacity*t.temp_k,water_ids,temperature_k=t.temp_k)
                # Even untracked reservoirs must not hold a dangling live link.
                self.phase_water_links=[link for link in self.phase_water_links if link[0]!=key]
                # No structural solid remains. Chemical gas stays in the parcel;
                # it will not react again until a future explicit transfer API.
                self.world.mechanics.remove(key)
                self.world.geometry.pop(key,None)
                self.thermal.pop(key,None)
                self.thermal_edges=[(a,c,g) for a,c,g in self.thermal_edges if a!=key and c!=key]
                self.heat_field_links=[(a,f,c,g) for a,f,c,g in self.heat_field_links if a!=key]
                # Links requiring a live structural body cannot be restored once
                # that body has been consumed. The parcel/gas mass remains owned.
                self.oxygen_links=[link for link in self.oxygen_links if link[0]!=key]
                self.reaction_heat_links=[link for link in self.reaction_heat_links if link[0]!=key]
                self.gas_source_links=[link for link in self.gas_source_links if link[0]!=key]
                self.surface_exchange_links=[link for link in self.surface_exchange_links if link.body_id!=key]
                self.reactive_sensible_links=[link for link in self.reactive_sensible_links if link.body_id!=key]
        for key,m in list(self.world.mixture.items()):
            if key not in self.thermal:continue
            t=self.thermal[key]
            events=self.reactor.step(m,t.temp_k,dt)
            q=sum(e.energy_j for e in events)
            t.add_energy(q)
            self.diagnostics.chemical_events+=len(events)
            self.diagnostics.reaction_heat_j+=q
            # Mixture is an isolated chemical parcel incl. gases. Does not imply
            # geometry/bulk-mass update until phase transport is implemented.
    def _water_step(self,dt):
        if self.water is None:return
        if self.hydrologic_cycle is not None:
            if self.soil_water is None:
                raise RuntimeError('hydrologic cycle missing soil owner')
            snow=(self.world.terrain.snowpack
                  if self.world.terrain is not None else None)
            report=self.hydrologic_cycle.exchange(
                self.water,self.soil_water,dt,snowpack=snow,
                ambient_k=self.ambient_k if snow is not None else None)
            self.diagnostics.atmosphere_rain_m3+=report['rain_m3']
            self.diagnostics.surface_evaporation_m3+=report['evaporation_m3']
            self.diagnostics.snow_accumulated_m3+=report['snowfall_m3']
            self.diagnostics.snow_melted_m3+=report['melt_m3']
            if snow is not None:
                self._refresh_mobile_terrain()
        sediment=(self.world.terrain.sediment_layer
                  if self.world.terrain is not None else None)
        prior_water=self.water.depth.copy() if sediment is not None else None
        fluxes=self.water.step(dt,return_flux=(sediment is not None))
        if sediment is not None:
            result=sediment.step(self.water,dt,prior_water,fluxes)
            self.diagnostics.sediment_entrained_kg+=result['eroded_m3']*sediment.dry_density
            self.diagnostics.sediment_settled_kg+=result['deposited_m3']*sediment.dry_density
            self.diagnostics.sediment_advected_kg+=result['advected_m3']*sediment.dry_density
            self._refresh_mobile_terrain()
        if self.soil_water is not None:
            amount=self.soil_water.infiltrate(self.water,dt)
            self.diagnostics.soil_infiltrated_m3+=amount
            self.diagnostics.soil_diffusion_substeps+=self.soil_water.lateral_diffusion(
                dt,self.water.dx)
            if self.local_plants is not None:
                flux=self.local_plants.step(self.soil_water,dt,ambient_k=self.ambient_k,
                                            insolation=self.local_insolation,
                                            per_plant_insolation=self._plant_light_factors())
                self.diagnostics.plant_carbon_assimilated_kg+=flux['assimilated_kg']
                self.diagnostics.plant_water_transpired_m3+=flux['transpired_m3']
                self._sync_plant_colliders()
    def _circuit_step(self,dt):
        if self.circuit is not None:
            _,_,joule=self.circuit.solve()
            self.diagnostics.electro_joule_j+=sum(joule.values())*dt
            for (_,_,index),watts in joule.items():
                if index in self.circuit_heat_map:
                    self.thermal[self.circuit_heat_map[index]].add_energy(watts*dt)
    def _fluid_forces(self,dt):
        if self.water is None:return
        w=self.water; ox,oy=self.water_origin_xy
        for b in self.world.mechanics.bodies.values():
            if b.static:continue
            ix=int(np.floor((b.position[0]-ox)/w.dx));iy=int(np.floor((b.position[1]-oy)/w.dx))
            if not (0<=ix<w.depth.shape[0] and 0<=iy<w.depth.shape[1]):continue
            water_level=w.terrain[ix,iy]+w.depth[ix,iy]
            if b.id in self.world.geometry:
                force=1000.*9.80665*voxel_displaced_volume(b,self.world.geometry[b.id],water_level)
            else:
                force=w.sphere_buoyancy(b.radius,b.position[2],water_level)
            if force>0:
                b.force[2]+=force
                b.force-=min(1.,force/max(b.mass*9.80665,1e-12))*3.*b.velocity
    def _charged_body_forces(self):
        from .electromagnetism import electric_force
        bodies=[b for b in self.world.mechanics.bodies.values() if b.charge!=0]
        for i,a in enumerate(bodies):
            for b in bodies[i+1:]:
                f=electric_force(a.charge,b.charge,b.position-a.position)
                if not a.static:a.force-=f
                if not b.static:b.force+=f
    def _contacts_to_wear(self,contacts):
        """Only *dynamic* impacts can trigger the reduced-order erosion proxy.

        A resting support contact has a nonzero impulse every solver step,
        but this normal impulse alone does not represent destructive work.
        Without tangential displacement data this model must not claim
        static-contact wear or ongoing slow abrasion. Both solid participants
        are eligible, and two solids share rather than duplicate the proxy
        impact energy budget.
        """
        protected_plant_bodies={link.body_id for link in self.plant_colliders.values()}
        # An active grasp owns a live body-local surface anchor. Until
        # cutting can remap anchors, spontaneous impact erosion must not
        # corrupt the link. Collision impulses and their reaction forces
        # are still integrated by Mechanics; only the wear proxy is skipped.
        protected_grasp_bodies={
            body_id for link in self.world.mechanics.grasps
            for body_id in (link.a,link.b)
        }
        protected_bodies=protected_plant_bodies|protected_grasp_bodies
        for contact in contacts:
            speed=abs(float(contact.relative_speed))
            if not math.isfinite(speed) or not math.isfinite(float(contact.impulse)):
                raise FloatingPointError('nonfinite CPU impact information')
            if contact.impulse<=0 or speed<.5:
                continue
            a=self.world.mechanics.bodies.get(contact.a)
            b=self.world.mechanics.bodies.get(contact.b) if contact.b is not None else None
            if a is None:
                continue
            # Rooted individual plants are authoritative PlantPopulation
            # biomass. Dynamic contact can exchange IMPULSE with them,
            # but it cannot erode biomass without a carbon/debris transfer.
            # Preserve the impact on any other editable solid participant.
            ids=[key for key in (contact.a,contact.b)
                 if key is not None and key in self.world.geometry
                 and key not in protected_bodies]
            if not ids:
                continue
            # Impulse^2/(2*m_eff) is a conservative MODEL PROXY for impact
            # work, not a measured dissipated energy or fracture threshold.
            effective_mass=(a.mass*b.mass/(a.mass+b.mass)) if b is not None else a.mass
            total_energy=min(1e7,contact.impulse**2/max(2*effective_mass,1e-12))
            for key in ids:
                body=self.world.mechanics.bodies.get(key)
                if body is None:
                    continue
                counterpart=(b if key==contact.a else a)
                sample=(contact.material_b if key==contact.a else contact.material_a)
                tool_name=sample or (counterpart.material if counterpart is not None
                                     else self.world.mechanics.ground_material)
                toolmat=get_material(tool_name)
                center=rotation_matrix(body.orientation).T@(contact.point-body.position)
                fraction=1./len(ids)
                removed=self.world.engrave(key,center,max(.02,body.radius*.25),
                                           total_energy*fraction,toolmat.name)
                self.diagnostics.eroded_mass_kg+=removed
    def _contact_heat_step(self,contacts,dt):
        """Credit measured CPU contact-loss Joules to collocated thermal owners.

        Real body ThermalNodes and real spatial HeatField3D cells share one
        per-contact finite dissipation budget. Invalid or out-of-volume grid
        mappings cannot create fictional heat at arbitrary cells. The entire
        transaction is prevalidated before any temperature or ledger changes.
        """
        if not (self.contact_heat_fractions or self.contact_grid_heat_links):
            return 0.
        m=self.world.mechanics
        planned_body={key:0. for key in self.contact_heat_fractions}
        planned_grid={}
        events=[]
        total=0.
        for contact in contacts:
            if contact.heat_processed:
                raise ValueError('contact heat event already processed')
            loss=float(contact.dissipated_energy_j)
            point=np.asarray(contact.point,dtype=float)
            if (not math.isfinite(loss) or loss<0 or point.shape!=(3,)
                or not np.isfinite(point).all()):
                raise ValueError('invalid measured contact energy or location')
            involved=[key for key in (contact.a,contact.b) if key is not None]
            if any(key not in m.bodies for key in involved):
                raise ValueError('contact heat requires real collision owners')
            allocations=[]
            for body in involved:
                fraction=self.contact_heat_fractions.get(body,0.)
                if fraction>0:
                    allocations.append(('body',body,None,loss*fraction,fraction))
                if body in self.contact_grid_heat_links:
                    field_id,origin,field_fraction=self.contact_grid_heat_links[body]
                    field=self.heat_fields.get(field_id)
                    if field is None:
                        raise ValueError('contact heat grid owner missing')
                    indexes=tuple(int(math.floor((point[i]-origin[i])/field.dx))
                                  for i in range(3))
                    if all(0<=ix<n for ix,n in zip(indexes,field.temperature.shape)):
                        allocations.append(
                            ('grid',body,(field_id,indexes),
                             loss*field_fraction,field_fraction))
                    # A contact outside a declared grid volume leaves that
                    # portion of the measured loss unresolved, never teleports
                    # a joule into a distant or clamped boundary cell.
            if math.fsum(part[4] for part in allocations)>1.+1e-12:
                raise ValueError('contact heat fractions exceed one collision loss')
            for kind,body,target,q,_ in allocations:
                if q<=0:
                    continue
                if not math.isfinite(q):
                    raise ValueError('contact heat flux overflow')
                total+=q
                if kind=='body':
                    planned_body[body]+=q
                else:
                    planned_grid[target]=planned_grid.get(target,0.)+q
                if (not math.isfinite(total) or
                    (kind=='body' and not math.isfinite(planned_body[body])) or
                    (kind=='grid' and not math.isfinite(planned_grid[target]))):
                    raise ValueError('contact heat source accumulation overflow')
                row=dict(
                    type='contact_heat_transfer',
                    domain='audited_impulse_kinetic_loss',
                    body_id=body,
                    other_body_id=(contact.b if body==contact.a else contact.a),
                    contact_point_m=[float(v) for v in point],
                    quantity_j=q,
                    measured_contact_loss_j=loss,
                    observed_interval_start_s=self.world.time,
                    observed_interval_end_s=self.world.time+dt,
                    time_precision='coupled_step_bracket',
                    derived_from='cpu_contact_kinetic_energy_audit')
                if kind=='body':
                    row['target_kind']='body_thermal_node'
                else:
                    row['target_kind']='3d_heat_field_cell'
                    row['heat_field_id']=target[0]
                    row['heat_cell']=list(target[1])
                events.append(row)
        remaining=m.contact_dissipation_j-m.contact_thermalized_j
        if (not math.isfinite(remaining) or
            total>remaining+max(1e-9,1e-11*abs(m.contact_dissipation_j))):
            raise ArithmeticError('contact heat allocation exceeds unresolved loss')
        for body,q in planned_body.items():
            if q<=0:
                continue
            node=self.thermal[body]
            cap=node.mass*node.heat_capacity
            if (not math.isfinite(node.temp_k) or node.temp_k<=0
                or not math.isfinite(cap) or cap<=0 or
                not math.isfinite(node.temp_k+q/cap)):
                raise ValueError('contact heat produces invalid body temperature')
        for (field_id,cell),q in planned_grid.items():
            grid=self.heat_fields[field_id]
            capacity=float(grid.capacity[cell])
            candidate=float(grid.temperature[cell])+q/capacity
            if (not math.isfinite(capacity) or capacity<=0 or
                not math.isfinite(candidate) or candidate<=0):
                raise ValueError('contact heat produces invalid grid temperature')
        next_total=m.contact_thermalized_j+total
        if not math.isfinite(next_total):
            raise ValueError('contact heat cumulative owner overflow')
        # All recipients, cumulative loss and provenance passed validation.
        for body,q in planned_body.items():
            if q>0:
                node=self.thermal[body]
                node.add_energy(q)
                m.bodies[body].temperature=node.temp_k
        for (field_id,cell),q in planned_grid.items():
            self.heat_fields[field_id].add_cell_heat_j(cell,q)
        m.contact_thermalized_j=next_total
        for contact in contacts:
            contact.heat_processed=True
        self.world.log.extend(events)
        return total

    def _grasp_heat_step(self,dt):
        """Credit actual per-grasp spring dashpot Joules to linked thermal bodies.

        This is dissipation already measured within the CPU Mechanics
        force integrator, not the spring's stored elastic release energy.
        All body targets and total cumulative budgets preflight before
        any owner is changed. Released gripper links are retired after
        crediting their final substep's measured damping work.
        """
        if not self.grasp_heat_links:
            return 0.
        m=self.world.mechanics
        if m.grasp_damping_processed:
            raise ValueError('grasp damping heat already processed this physics step')
        active={g.id:g for g in m.grasps}
        plan={}
        events=[]
        total=0.
        for gid,(a,b,share_a,share_b) in sorted(self.grasp_heat_links.items()):
            g=active.get(gid)
            if g is not None and (g.a,g.b)!=(a,b):
                raise ValueError('grasp damping source identity mismatch')
            source=float(m.last_grasp_damping_j.get(gid,0.))
            if not math.isfinite(source) or source<0:
                raise ValueError('invalid measured grasp damping work')
            for target,share in ((a,share_a),(b,share_b)):
                if share<=0:
                    continue
                if target not in self.thermal or target not in m.bodies:
                    raise ValueError('grasp damping heat target missing')
                amount=source*share
                if amount<=0:
                    continue
                plan[target]=plan.get(target,0.)+amount
                total+=amount
                if not math.isfinite(plan[target]) or not math.isfinite(total):
                    raise ValueError('grasp damping heat allocation overflow')
                events.append(dict(
                    type='grasp_damping_heat_transfer',
                    domain='measured_spring_dashpot_dissipation',
                    grasp_id=gid,source_body_id=a,other_body_id=b,
                    heated_body_id=target,quantity_j=amount,
                    measured_damping_j=source,
                    observed_interval_start_s=self.world.time,
                    observed_interval_end_s=self.world.time+dt,
                    time_precision='coupled_step_bracket',
                    derived_from='cpu_grasp_dashpot_work_integral'))
        remaining=m.grasp_damping_heat_j-m.grasp_thermalized_j
        if (not math.isfinite(remaining) or
            total>remaining+max(1e-9,1e-11*abs(m.grasp_damping_heat_j))):
            raise ArithmeticError('grasp heat allocation exceeds measured damping')
        for body,heat_j in plan.items():
            node=self.thermal[body]
            cap=node.mass*node.heat_capacity
            if (not math.isfinite(cap) or cap<=0 or
                not math.isfinite(node.temp_k) or node.temp_k<=0 or
                not math.isfinite(node.temp_k+heat_j/cap)):
                raise ValueError('invalid grasp damping thermal state')
        updated=m.grasp_thermalized_j+total
        if not math.isfinite(updated):
            raise ValueError('grasp damping cumulative thermal budget overflow')
        for body,heat_j in plan.items():
            node=self.thermal[body]
            node.add_energy(heat_j)
            m.bodies[body].temperature=node.temp_k
        m.grasp_thermalized_j=updated
        m.grasp_damping_processed=True
        self.world.log.extend(events)
        for gid in list(self.grasp_heat_links):
            if gid not in active:
                del self.grasp_heat_links[gid]
        return total

    def contact_structure_response(self, body_id, model, fixed_nodes, young_pa, poisson):
        """Equivalent static response to the last CPU contact window's average load.

        The supplied TetModel uses the static voxel box's local coordinates.
        Returned elastic energy is diagnostic and has no World energy ownership.
        """
        from .fem import TetModel
        window=self._last_contact_window
        if window is None:
            raise RuntimeError('a successful discrete contact window is required')
        start,end,contacts,poses,engine=window
        if (end<=start or end!=self.world.time or contacts is not self.world.mechanics.last_contacts
                or engine is not self.world._native_runtime):
            raise RuntimeError('contact window is stale or came from another mechanics engine')
        body=self.world.mechanics.bodies.get(body_id)
        solid=self.world.geometry.get(body_id)
        pose=poses.get(body_id)
        if body is None or solid is None or not body.static or pose is None:
            raise ValueError('contact structure requires an observed static voxel body')
        if (pose[0] is not body or not np.array_equal(body.position,pose[1])
            or not np.array_equal(body.orientation,pose[2]) or body.geometry_revision!=pose[3]
            or solid.revision!=body.geometry_revision):
            raise RuntimeError('contact structure pose or geometry revision changed')
        if not isinstance(model,TetModel) or not solid.cells.all():
            raise ValueError('contact structure requires a TetModel and a fully occupied voxel box')
        lower=solid.origin
        upper=solid.origin+np.array(solid.cells.shape)*solid.pitch
        if (not np.allclose(model.xyz.min(axis=0),lower,rtol=0.,atol=1e-10)
            or not np.allclose(model.xyz.max(axis=0),upper,rtol=0.,atol=1e-10)
            or not math.isclose(model.volume(),solid.occupied*solid.cell_volume,rel_tol=1e-10,abs_tol=1e-14)):
            raise ValueError('FEM reference volume must match the source voxel box')
        fixed=np.asarray(fixed_nodes)
        if (fixed.ndim!=1 or fixed.dtype.kind not in 'iu' or fixed.size==0
            or np.any(fixed<0) or np.any(fixed>=len(model.xyz))):
            raise ValueError('fixed nodes must be valid integer FEM node indices')
        rotation=rotation_matrix(body.orientation)
        points=[]
        forces=[]
        samples=[]
        for contact in contacts:
            if body_id not in (contact.a,contact.b):
                continue
            is_a=body_id==contact.a
            revision=contact.geometry_revision_a if is_a else contact.geometry_revision_b
            point=contact.point_a_local if is_a else contact.point_b_local
            if (revision!=body.geometry_revision or point is None or contact.impulse_on_a is None
                or contact.duration_s is None or not math.isfinite(contact.duration_s) or contact.duration_s<=0
                or contact.substep_index is None or contact.substep_index<0
                or (contact.substep_index+1)*contact.duration_s>end-start+1e-12):
                raise RuntimeError('contact lacks matching geometry or calibrated sample metadata')
            points.append(point)
            sign=1. if is_a else -1.
            local_impulse=rotation.T@(sign*contact.impulse_on_a)
            forces.append(local_impulse/(end-start))
            samples.append(dict(point_local_m=point.tolist(),impulse_local_n_s=local_impulse.tolist(),
                                substep_index=contact.substep_index,duration_s=contact.duration_s,
                                observation_interval_start_s=start+contact.substep_index*contact.duration_s,
                                observation_interval_end_s=start+(contact.substep_index+1)*contact.duration_s))
        loads=model.surface_point_forces(np.asarray(points).reshape((-1,3)),
                                        np.asarray(forces).reshape((-1,3)))
        result=model.solve(young_pa,poisson,fixed,loads)
        balance=loads+result.reaction_forces
        force_error=float(np.linalg.norm(balance.sum(axis=0)))
        moment_error=float(np.linalg.norm(np.cross(model.xyz,balance).sum(axis=0)))
        if (not math.isfinite(force_error) or not math.isfinite(moment_error)
            or force_error>1e-8 or moment_error>1e-8
            or not np.isfinite(result.stress).all()
            or not math.isfinite(result.strain_energy_j) or result.strain_energy_j<0.):
            raise ArithmeticError('equivalent static solution failed force/moment or energy validation')
        return dict(body_id=body_id,geometry_revision=body.geometry_revision,
                    response_kind='equivalent_static_window_average',
                    constitutive_model='homogeneous_isotropic_linear_elastic',
                    young_pa=float(young_pa),poisson=float(poisson),
                    physical_deformation_applied=False,
                    time_start_s=start,time_end_s=end,contact_count=len(points),
                    contact_samples=samples,
                    nodal_forces_local_n=loads.tolist(),
                    displacement_local_m=result.displacement.tolist(),stress_pa=result.stress.tolist(),
                    support_forces_local_n=result.reaction_forces.tolist(),
                    equivalent_strain_energy_j=result.strain_energy_j,
                    force_balance_residual_n=force_error,
                    moment_balance_residual_n_m=moment_error)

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
        if self.grasp_heat_links and (native is not None or ballistic_ccd):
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
            if self.plant_colliders:
                raise RuntimeError('plant collider growth and carbon sync require CPU mechanics')
            if self.physical_animals:
                raise RuntimeError('physical animal controller needs CPU mechanics')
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
        from .electromagnetism import Resistor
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
