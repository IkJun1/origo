"""One atomic active-region boundary step for surface water, soil water and heat.

Physical ownership is retained by SurfaceWater, SoilWaterGrid, HeatField3D.
A candidate clone is the only mutable work area; a failure in ANY solver
aborts the entire boundary batch without touching the authoritative owner
grids. The global World clock and all inactive regions are managed by a
separate scheduler and are intentionally not advanced by this function.

W04/F03/T01/I01 *partial* implementation, not full thermo-hydraulic PDE
coupling, real Darcy groundwater, phase transport or dormant-chunk exchange.
"""
from __future__ import annotations

import math
from collections.abc import Mapping

from systema.w_world.active_region_water import exchange_active_region_water
from systema.g_ecology.ecohydrology import SoilWaterGrid
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.fluids import SurfaceWater
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.w_world.gas_boundary_transport import exchange_gas_region_boundaries
from systema.w_world.heat_boundary_transport import exchange_heat_region_boundaries


def exchange_active_region_fields(
    surface_grids: Mapping[tuple[int, int], SurfaceWater],
    soil_grids: Mapping[tuple[int, int], SoilWaterGrid],
    heat_grids: Mapping[tuple[int, int], HeatField3D],
    *, duration_s: float,
    gas_grids: Mapping[tuple[int,int], GasSpeciesField3D] | None = None,
    trace_faces: bool = False,
) -> dict:
    """Simultaneous *transaction* across three actual field owners.

    The independent water/heat spatial fluxes are computed from initial
    state, not coupled by an equation of state or latent heat. The caller
    must own scheduling of local water/heat sources and the World clock.
    """
    if type(trace_faces) is not bool:
        raise ValueError('trace_faces must be boolean')
    if (not isinstance(surface_grids, Mapping) or
        not isinstance(soil_grids, Mapping) or
        not isinstance(heat_grids, Mapping) or
        not surface_grids or not
        (set(surface_grids)==set(soil_grids)==set(heat_grids))):
        raise ValueError('all active tile sets must have identical region ownership')
    if len(surface_grids)>4096:
        raise ValueError('too many active regions')
    if gas_grids is not None and (not isinstance(gas_grids,Mapping) or
                                  set(gas_grids)!=set(surface_grids)):
        raise ValueError('gas fields must share the active region owner keys')
    seen_surface=set()
    seen_soil=set()
    seen_heat=set()
    seen_gas=set()
    staged_surface={}
    staged_soil={}
    staged_heat={}
    staged_gas={} if gas_grids is not None else None
    for key in surface_grids:
        surface=surface_grids[key]
        soil=soil_grids[key]
        heat=heat_grids[key]
        if not (isinstance(surface,SurfaceWater) and
                isinstance(soil,SoilWaterGrid) and
                isinstance(heat,HeatField3D)):
            raise ValueError('expected surface, soil and 3D heat owners')
        if (id(surface) in seen_surface or
            id(soil) in seen_soil or
            id(heat) in seen_heat):
            raise ValueError('one physical owner cannot inhabit two regions')
        seen_surface.add(id(surface))
        seen_soil.add(id(soil))
        seen_heat.add(id(heat))
        if (surface.depth.shape!=soil.water_m3.shape or
            surface.depth.shape!=heat.temperature.shape[:2] or
            not math.isclose(surface.dx, heat.dx, rel_tol=1e-12, abs_tol=0.)):
            raise ValueError('tile physical grid extent/pitch mismatch')
        staged_surface[key]=SurfaceWater(
            surface.depth.copy(),surface.terrain.copy(),surface.dx,
            surface.flow_coeff)
        staged_soil[key]=SoilWaterGrid.from_dict(soil.to_dict())
        staged_heat[key]=HeatField3D.from_dict(heat.to_dict())
        if gas_grids is not None:
            gas=gas_grids[key]
            if not isinstance(gas,GasSpeciesField3D):
                raise ValueError('expected GasSpeciesField3D region owner')
            if id(gas) in seen_gas:
                raise ValueError('one gas owner cannot inhabit two active regions')
            seen_gas.add(id(gas))
            if (gas.shape!=heat.temperature.shape or
                not math.isclose(gas.dx,heat.dx,rel_tol=1e-12,abs_tol=0.)):
                raise ValueError('gas and heat spatial tile geometry mismatch')
            staged_gas[key]=GasSpeciesField3D.from_dict(gas.to_dict())

    before_water=math.fsum(surface_grids[k].volume_m3+
                           soil_grids[k].stored_water_m3+
                           soil_grids[k].atmospheric_water_m3
                           for k in surface_grids)
    before_heat=math.fsum(heat_grids[k].energy_j for k in heat_grids)

    water=exchange_active_region_water(
        staged_surface,staged_soil,duration_s=duration_s,
        trace_faces=trace_faces)
    heat=exchange_heat_region_boundaries(
        staged_heat,duration_s=duration_s,trace_faces=trace_faces)
    gas=None
    if staged_gas is not None:
        gas=exchange_gas_region_boundaries(
            staged_gas,duration_s=duration_s,trace_faces=trace_faces)

    after_water=math.fsum(staged_surface[k].volume_m3+
                          staged_soil[k].stored_water_m3+
                          staged_soil[k].atmospheric_water_m3
                          for k in staged_surface)
    after_heat=math.fsum(staged_heat[k].energy_j for k in staged_heat)
    if (not all(math.isfinite(v) for v in
                (before_water,after_water,before_heat,after_heat)) or
        not math.isclose(before_water,after_water,rel_tol=2e-12,abs_tol=1e-11) or
        not math.isclose(before_heat,after_heat,rel_tol=2e-12,abs_tol=1e-9)):
        raise ArithmeticError('cross-domain region conservation audit failed')

    if trace_faces:
        # Independent, *read-only* audit of the signed directional reports.
        # All quantities originated at the solver's actual face updates,
        # including donor/receiver limiters, not reconstructed from a
        # duplicate inventory or guessed from post-step net cell changes.
        items=[
            (water['surface'], 'transferred_m3', 1e-11),
            (water['soil'], 'transferred_m3', 1e-11),
            (heat, 'energy_transferred_j', 1e-9),
        ]
        for report,metric,atol in items:
            total=math.fsum(
                float(entry['quantity']) for entry in report['face_transfers'])
            if not math.isclose(total,report[metric],rel_tol=2e-12,abs_tol=atol):
                raise ArithmeticError('directed face ledger disagrees with physical solver')
        if gas is not None:
            for species,quantity in gas['transported_moles'].items():
                total=math.fsum(float(entry['quantity'])
                                for entry in gas['face_transfers']
                                if entry['species']==species)
                if not math.isclose(total,quantity,rel_tol=2e-12,abs_tol=1e-11):
                    raise ArithmeticError('species face ledger disagrees with physical solver')

        # Stronger local conservation check: a face event must also predict
        # the exact net STOCK CHANGE OF EACH REAL REGION. Global conservation
        # alone cannot detect that a donor was incorrectly identified.
        def check_owner_flows(events,from_owners,to_owners,get_stock,atol):
            delta={key:[] for key in from_owners}
            for entry in events:
                source=tuple(entry['source_region'])
                target=tuple(entry['target_region'])
                q=float(entry['quantity'])
                if (source not in delta or target not in delta or
                    sum(abs(source[i]-target[i]) for i in (0,1))!=1 or
                    not math.isfinite(q) or q<=0):
                    raise ArithmeticError('invalid directed physical face ownership')
                delta[source].append(-q)
                delta[target].append(q)
            for key in sorted(delta):
                initial=get_stock(from_owners[key])
                final=get_stock(to_owners[key])
                if not math.isclose(
                    initial+math.fsum(delta[key]),final,
                    rel_tol=2e-12,abs_tol=atol):
                    raise ArithmeticError('regional face direction failed stock-change audit')
        check_owner_flows(
            water['surface']['face_transfers'],
            surface_grids,staged_surface,
            lambda owner:owner.volume_m3,1e-10)
        check_owner_flows(
            water['soil']['face_transfers'],
            soil_grids,staged_soil,
            lambda owner:owner.stored_water_m3,1e-10)
        check_owner_flows(
            heat['face_transfers'],
            heat_grids,staged_heat,
            lambda owner:owner.energy_j,1e-8)
        if gas is not None:
            for species in sorted(gas['moles_before']):
                records=[entry for entry in gas['face_transfers']
                         if entry['species']==species]
                check_owner_flows(
                    records,gas_grids,staged_gas,
                    lambda owner:owner.total_moles(species),1e-11)

    # The only authoritative commit point. Object identities remain stable.
    for key in staged_surface:
        surface_grids[key].depth=staged_surface[key].depth
        soil_grids[key].water_m3=staged_soil[key].water_m3
        heat_grids[key].temperature=staged_heat[key].temperature
        if staged_gas is not None:
            gas_grids[key].concentrations=staged_gas[key].concentrations
    result=dict(water=water,heat=heat,
                total_water_before_m3=before_water,
                total_water_after_m3=after_water,
                total_heat_before_j=before_heat,
                total_heat_after_j=after_heat)
    if gas is not None:
        result['gas']=gas
    return result
