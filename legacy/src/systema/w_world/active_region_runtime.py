"""CPU World-clock integration for persistent active regional 2D/3D fields.

This is a small, strict owner of World+active field snapshots. It keeps ONE
authoritative World.time and atomically commits a shared boundary exchange
and a real CPU World.advance. The separate regional grid owners are saved in
the same archive as the World, avoiding an untracked second persistence path.

This does not synchronize dormant regions, native-engine internal states,
global ecology groundwater_m or full high-fidelity multiphysics.
"""
from __future__ import annotations

import json
from pathlib import Path
from collections.abc import Mapping

from systema.w_world.active_region_fields import exchange_active_region_fields
from systema.g_ecology.ecohydrology import SoilWaterGrid
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.fluids import SurfaceWater
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.w_world.world import World
from systema.w_world.inter_region_wind import RegionalWindFace,exchange_wind_gas_region_boundaries
from systema.w_world.inter_region_wind_heat import exchange_wind_heat_region_boundaries
from systema.t_thermal.radiative_heat import RadiativePatchLink,exchange_radiative_patch_heat


class ActiveRegionFieldWorld:
    """A candidate-committed CPU World with explicitly owned active region fields."""

    def __init__(self, world: World,
                 surface_tiles: Mapping[tuple[int, int], SurfaceWater],
                 soil_tiles: Mapping[tuple[int, int], SoilWaterGrid],
                 heat_tiles: Mapping[tuple[int, int], HeatField3D],
                 gas_tiles: Mapping[tuple[int, int], GasSpeciesField3D] | None = None,
                 wind_faces: tuple[RegionalWindFace,...] | None = None,
                 radiative_links: tuple[RadiativePatchLink,...] | None = None):
        if not isinstance(world, World):
            raise ValueError('expected World as authoritative clock/physics owner')
        if world._native_runtime is not None and not getattr(world._native_runtime,'_default_chrono',False):
            raise ValueError('custom native mechanics state is not snapshot-capable in this runtime')
        if world._topology_guards or world._geometry_edit_guards:
            raise ValueError('World contains live external ownership guards that cannot be snapshotted')
        if (not isinstance(surface_tiles, Mapping) or
            not isinstance(soil_tiles, Mapping) or
            not isinstance(heat_tiles, Mapping) or
            not surface_tiles or
            not (set(surface_tiles)==set(soil_tiles)==set(heat_tiles))):
            raise ValueError('active region field ownership sets must match')
        self.world=world
        self.surface_tiles=dict(surface_tiles)
        self.soil_tiles=dict(soil_tiles)
        self.heat_tiles=dict(heat_tiles)
        if gas_tiles is not None and (not isinstance(gas_tiles, Mapping) or
                                      set(gas_tiles) != set(surface_tiles)):
            raise ValueError('gas tiles must share the exact active region keys')
        self.gas_tiles=None if gas_tiles is None else dict(gas_tiles)
        if wind_faces is not None and not isinstance(wind_faces,(list,tuple)):
            raise ValueError('wind faces must be a sequence of physical boundary records')
        self.wind_faces=tuple(() if wind_faces is None else wind_faces)
        if self.wind_faces and self.gas_tiles is None:
            raise ValueError('wind boundary requires registered 3D gas owners')
        if any(not isinstance(f,RegionalWindFace) for f in self.wind_faces):
            raise ValueError('wind boundary expects immutable RegionalWindFace owners')
        if len({(f.region_a,f.region_b) for f in self.wind_faces})!=len(self.wind_faces):
            raise ValueError('duplicate regional wind ownership')
        self.wind_faces=tuple(sorted(self.wind_faces,
                          key=lambda f:(f.region_a,f.region_b)))
        if radiative_links is not None and not isinstance(radiative_links,(list,tuple)):
            raise ValueError('radiative links must be a sequence')
        self.radiative_links=tuple(() if radiative_links is None else radiative_links)
        if any(not isinstance(link,RadiativePatchLink) for link in self.radiative_links):
            raise ValueError('radiative patch links must be immutable records')
        identifiers=[tuple(sorted(((item.region_a,item.cell_a),
                                   (item.region_b,item.cell_b))))
                     for item in self.radiative_links]
        if len(set(identifiers))!=len(identifiers):
            raise ValueError('duplicate radiation patch owner pair')
        self.radiative_links=tuple(sorted(self.radiative_links,
            key=lambda item:(item.region_a,item.cell_a,item.region_b,item.cell_b)))

    def advance(self, seconds: float, *, physics_step: float = 1./120.,
                local_transport: bool = False,
                adaptive_boundary: bool = False,
                max_boundary_substeps: int = 128,
                trace_face_ledger: bool = False,
                gas_heat_advection: bool = False,
                thermal_buoyancy: bool = False,
                buoyancy_reference_k: float = 300.,
                wind_heat_exchange: bool = False,
                wind_heat_reference_k: float = 300.,
                radiative_heat_exchange: bool = False,
                water_vapor_phase: bool = False,
                phase_relaxation_s_inv: float = .5) -> dict:
        """Atomically integrate World and owned region fields.

        Opt-in CFL adaptation halves a *whole coupled step* (local half,
        region interface, local half, CPU World) and retries from the SAME
        original snapshot if a boundary CFL limit is exceeded. Individual
        accepted substeps do not become globally visible until every step
        has passed. The physics time is advanced by the total requested dt
        exactly once, up to floating-point time representation.

        This is time refinement, NOT spatial LOD or a variable-density
        Navier-Stokes solver; no failed state is ever committed.
        """
        import math
        native=self.world._native_runtime
        if native is not None and not getattr(native,'_default_chrono',False):
            raise RuntimeError('custom native engine internals cannot be cloned atomically')
        if self.world._topology_guards or self.world._geometry_edit_guards:
            raise RuntimeError('live external ownership guards cannot be cloned atomically')
        if (type(local_transport) is not bool or
            type(adaptive_boundary) is not bool or
            type(trace_face_ledger) is not bool or
            type(gas_heat_advection) is not bool or
            type(thermal_buoyancy) is not bool or
            type(wind_heat_exchange) is not bool or
            type(radiative_heat_exchange) is not bool or
            type(water_vapor_phase) is not bool):
            raise ValueError('transport switches must be boolean')
        if water_vapor_phase and not local_transport:
            raise ValueError('water vapor phase requires local_transport=True')
        if water_vapor_phase and self.gas_tiles is None:
            raise ValueError('water vapor phase requires H2O gas owners')
        if wind_heat_exchange and not self.wind_faces:
            raise ValueError('wind heat exchange requires registered wind faces')
        if radiative_heat_exchange and not self.radiative_links:
            raise ValueError('radiative heat exchange requires registered patch links')
        if thermal_buoyancy and not gas_heat_advection:
            raise ValueError('thermal buoyancy requires gas_heat_advection=True')
        if gas_heat_advection and not local_transport:
            raise ValueError('gas heat advection requires local_transport=True')
        if gas_heat_advection and self.gas_tiles is None:
            raise ValueError('gas heat advection requires registered gas flow owners')
        if (type(max_boundary_substeps) is not int or
            not 1 <= max_boundary_substeps <= 4096):
            raise ValueError('adaptive boundary step budget must be 1..4096')
        if isinstance(seconds,bool):
            raise ValueError('invalid finite world step duration')
        try:
            requested=float(seconds)
        except (TypeError,ValueError,OverflowError) as exc:
            raise ValueError('invalid finite world step duration') from exc
        if not math.isfinite(requested) or requested < 0:
            raise ValueError('invalid finite world step duration')

        # Only CFL / Courant instability may request retry. Structural
        # errors, capacity or energy failures are always propagated.
        def _cfl_failure(exc):
            message=str(exc).lower()
            return ('cfl' in message or 'courant' in message or
                    'stability' in message)

        def _one_step(candidate, dt):
            first_local=second_local=None
            if local_transport and dt>0:
                from systema.w_world.local_region_fields import integrate_local_region_fields
                first_local=integrate_local_region_fields(
                    candidate.surface_tiles,candidate.soil_tiles,
                    candidate.heat_tiles,duration_s=dt/2.,
                    gas=candidate.gas_tiles,
                    gas_heat_advection=gas_heat_advection,
                    thermal_buoyancy=thermal_buoyancy,
                    buoyancy_reference_k=buoyancy_reference_k,
                    water_vapor_phase=water_vapor_phase,
                    phase_relaxation_s_inv=phase_relaxation_s_inv)
            boundary=exchange_active_region_fields(
                candidate.surface_tiles,candidate.soil_tiles,
                candidate.heat_tiles,duration_s=dt,
                gas_grids=candidate.gas_tiles,
                trace_faces=trace_face_ledger)
            if candidate.wind_faces:
                # The physical tracer stock is the EXISTING gas-cell owner.
                # Wind is prescribed, coarse-volume-balanced boundary data;
                # it does not invent a second atmospheric inventory/clock.
                boundary['wind_gas']=exchange_wind_gas_region_boundaries(
                    candidate.gas_tiles,candidate.wind_faces,
                    duration_s=dt,trace_faces=trace_face_ledger)
                if wind_heat_exchange:
                    boundary['wind_heat']=exchange_wind_heat_region_boundaries(
                        candidate.heat_tiles,candidate.gas_tiles,
                        candidate.wind_faces,duration_s=dt,
                        reference_k=wind_heat_reference_k,
                        trace_faces=trace_face_ledger)
            if radiative_heat_exchange:
                boundary['radiative_heat']=exchange_radiative_patch_heat(
                    candidate.heat_tiles,candidate.radiative_links,
                    duration_s=dt,trace_faces=trace_face_ledger)
            if local_transport and dt>0:
                second_local=integrate_local_region_fields(
                    candidate.surface_tiles,candidate.soil_tiles,
                    candidate.heat_tiles,duration_s=dt/2.,
                    gas=candidate.gas_tiles,
                    gas_heat_advection=gas_heat_advection,
                    thermal_buoyancy=thermal_buoyancy,
                    buoyancy_reference_k=buoyancy_reference_k,
                    water_vapor_phase=water_vapor_phase,
                    phase_relaxation_s_inv=phase_relaxation_s_inv)
            begin_s=candidate.world.time
            candidate.world.advance(dt,physics_step=physics_step)
            if trace_face_ledger:
                # Provenance is lifted from the actual (already budget-audited)
                # solver faces, not a new accounting owner. Every event is
                # durably included in the candidate World checkpoint.
                journal=[]
                domains=[
                    ('surface_water',boundary['water']['surface'],None),
                    ('soil_water',boundary['water']['soil'],None),
                    ('sensible_heat',boundary['heat'],None),
                ]
                if boundary.get('gas') is not None:
                    domains.append(('gas_species',boundary['gas'],True))
                if boundary.get('wind_gas') is not None:
                    domains.append(('wind_gas_species',
                                    boundary['wind_gas'],True))
                if boundary.get('wind_heat') is not None:
                    domains.append(('wind_sensible_heat',
                                    boundary['wind_heat'],False))
                for domain,report,is_gas in domains:
                    for row in report.get('face_transfers',()):
                        quantity=float(row['quantity'])
                        if not math.isfinite(quantity) or quantity<=0:
                            raise ArithmeticError('invalid physical regional face transfer')
                        journal.append(dict(
                            type='regional_flux_transfer',
                            domain=domain,
                            resource=(row['species'] if is_gas else
                                      'sensible_heat' if domain in ('sensible_heat','wind_sensible_heat')
                                      else 'water'),
                            source_region=list(row['source_region']),
                            target_region=list(row['target_region']),
                            quantity=quantity,unit=row['unit'],
                            observed_interval_start_s=begin_s,
                            observed_interval_end_s=candidate.world.time,
                            time_precision='world_substep_bracket',
                            derived_from=(
                                'prescribed_balanced_wind_face_solver'
                                if domain=='wind_gas_species'
                                else 'prescribed_wind_temperature_contrast_exchange'
                                if domain=='wind_sensible_heat'
                                else 'authoritative_conservative_face_solver')))
                if radiative_heat_exchange:
                    for row in boundary['radiative_heat'].get('face_transfers',()):
                        journal.append(dict(
                            type='radiative_heat_transfer',
                            domain='paired_surface_radiation',
                            source_region=list(row['source_region']),
                            source_cell=list(row['source_cell']),
                            target_region=list(row['target_region']),
                            target_cell=list(row['target_cell']),
                            quantity=float(row['quantity']),unit='J',
                            observed_interval_start_s=begin_s,
                            observed_interval_end_s=candidate.world.time,
                            time_precision='world_substep_bracket',
                            derived_from='diffuse_gray_stefan_boltzmann_patch_solver'))
                if water_vapor_phase:
                    for operator_position,half in (
                        ('before_boundary',first_local),
                        ('after_boundary',second_local)):
                        phase=half.get('phase_exchange') if half is not None else None
                        if phase is None:
                            continue
                        for row in phase['region_changes']:
                            evaporated=row['evaporated_moles']
                            condensed=row['condensed_moles']
                            if evaporated==0 and condensed==0:
                                continue
                            journal.append(dict(
                                type='regional_phase_change',
                                domain='surface_water_to_H2O_gas',
                                region=list(row['region']),
                                evaporated_moles=evaporated,
                                condensed_moles=condensed,
                                net_vaporized_moles=row['net_vaporized_moles'],
                                latent_energy_to_vapor_j=row['latent_energy_to_vapor_j'],
                                observed_interval_start_s=begin_s,
                                observed_interval_end_s=candidate.world.time,
                                time_precision='world_substep_bracket',
                                operator_position=operator_position,
                                derived_from='restricted_saturation_relaxation_phase_solver'))
                if len(journal)>2048:
                    raise ValueError('physical event journal exceeds 2048 events per step')
                candidate.world.log.extend(journal)
            return boundary,first_local,second_local

        initial_time=self.world.time
        divisions=1
        attempts=0
        while True:
            attempts+=1
            # Reset even if a later subdivision in a prior trial failed.
            candidate=type(self).from_dict(self.to_dict())
            if native is not None:
                candidate.world.adopt_native_runtime(native)   # the engine continues on the clone
            boundaries=[]
            last_locals=(None,None)
            try:
                for index in range(divisions):
                    # Preserve sum(dt_i)==requested as closely as possible.
                    # Avoid accumulating an incremental time-delta drift
                    # by making the final subdivision the exact remainder.
                    h=(requested/divisions if index<divisions-1
                       else requested-(divisions-1)*(requested/divisions))
                    result,first_local,second_local=_one_step(candidate,h)
                    boundaries.append(result)
                    last_locals=(first_local,second_local)
                break
            except ValueError as exc:
                if (not adaptive_boundary or not _cfl_failure(exc)
                    or divisions*2>max_boundary_substeps):
                    raise
                divisions*=2

        # All step attempts are staged; this is the ONE authoritative commit.
        self.world=candidate.world
        self.surface_tiles=candidate.surface_tiles
        self.soil_tiles=candidate.soil_tiles
        self.heat_tiles=candidate.heat_tiles
        self.gas_tiles=candidate.gas_tiles
        report=dict(world_time_before_s=initial_time,
                    world_time_after_s=self.world.time,
                    boundary=boundaries[-1])
        if local_transport:
            report['local_half_steps']=last_locals
            report['operator_split']='local-half / region-face / local-half'
        if adaptive_boundary:
            # 'boundary' retains its legacy LAST-step meaning. Flux totals
            # below instead sum all committed physical face transfers from
            # the solver's own per-substep reports (no parallel shadow stock).
            species=sorted({name for r in boundaries
                            for name in (r.get('gas') or {}).get(
                                'transported_moles',{})})
            total_flux=dict(
                surface_water_m3=math.fsum(
                    r['water']['surface']['transferred_m3']
                    for r in boundaries),
                soil_water_m3=math.fsum(
                    r['water']['soil']['transferred_m3']
                    for r in boundaries),
                sensible_heat_j=math.fsum(
                    r['heat']['energy_transferred_j']
                    for r in boundaries),
                gas_species_moles={
                    name:math.fsum(
                        (r.get('gas') or {}).get('transported_moles',{}).get(name,0.)
                        for r in boundaries)
                    for name in species})
            if self.wind_faces:
                total_flux['wind_species_moles']={
                    name:math.fsum(
                        (r.get('wind_gas') or {}).get(
                            'transported_moles',{}).get(name,0.)
                        for r in boundaries)
                    for name in sorted({n for r in boundaries
                        for n in (r.get('wind_gas') or {}).get(
                            'transported_moles',{})})}
            if radiative_heat_exchange:
                total_flux['radiative_sensible_heat_j']=math.fsum(
                    r['radiative_heat']['energy_transferred_j']
                    for r in boundaries)
            if wind_heat_exchange:
                total_flux['wind_sensible_heat_j']=math.fsum(
                    r['wind_heat']['energy_transferred_j']
                    for r in boundaries)
            report['adaptive_boundary']=dict(
                requested_duration_s=requested,
                substeps=divisions,
                attempted_refinements=attempts-1,
                substep_duration_s=requested/divisions,
                integrated_absolute_flux=total_flux,
                boundary_reports_scope='per-substep',
                boundary_reports=boundaries)
        return report

    def to_dict(self) -> dict:
        tiles=[]
        for x,y in sorted(self.surface_tiles):
            s=self.surface_tiles[(x,y)]
            tiles.append(dict(
                x=x,y=y,
                surface=dict(depth=s.depth.tolist(),
                             terrain=s.terrain.tolist(),
                             dx=s.dx,flow_coeff=s.flow_coeff),
                soil=self.soil_tiles[(x,y)].to_dict(),
                heat=self.heat_tiles[(x,y)].to_dict(),
                **({} if self.gas_tiles is None else
                   {'gas':self.gas_tiles[(x,y)].to_dict()})))
        result=dict(version=1 if self.gas_tiles is None else 2,
                    world=self.world.to_dict(),active_tiles=tiles)
        if self.wind_faces:
            result['wind_faces']=[f.to_dict() for f in self.wind_faces]
        if self.radiative_links:
            result['radiative_links']=[link.to_dict() for link in self.radiative_links]
        return result

    @classmethod
    def from_dict(cls, record: dict) -> ActiveRegionFieldWorld:
        if not isinstance(record,dict) or record.get('version') not in (1,2):
            raise ValueError('unsupported active-region snapshot version')
        world=World.from_dict(record['world'])
        surface={}
        soil={}
        heat={}
        gas={}
        for tile in record['active_tiles']:
            key=(tile['x'],tile['y'])
            if key in surface:
                raise ValueError('duplicate active region in snapshot')
            s=tile['surface']
            surface[key]=SurfaceWater(s['depth'],s['terrain'],s['dx'],s['flow_coeff'])
            soil[key]=SoilWaterGrid.from_dict(tile['soil'])
            heat[key]=HeatField3D.from_dict(tile['heat'])
            if record['version']==2:
                gas[key]=GasSpeciesField3D.from_dict(tile['gas'])
        faces=tuple(RegionalWindFace.from_dict(d)
                    for d in record.get('wind_faces',()))
        radiative=tuple(RadiativePatchLink.from_dict(d)
                        for d in record.get('radiative_links',()))
        return cls(world,surface,soil,heat,
                   None if record['version']==1 else gas,
                   wind_faces=faces,radiative_links=radiative)

    def save(self, path: str | Path) -> str:
        target=Path(path)
        target.parent.mkdir(parents=True,exist_ok=True)
        stage=target.with_suffix(target.suffix+'.tmp')
        stage.write_text(json.dumps(self.to_dict(),separators=(',',':')),
                         encoding='utf-8')
        stage.replace(target)
        return str(target)

    @classmethod
    def load(cls, path: str | Path) -> ActiveRegionFieldWorld:
        return cls.from_dict(json.loads(Path(path).read_text(encoding='utf-8')))
