"""Atomic in-tile water/heat/passive-gas reference transport for active regions.

The same physical owner grids used for cross-region transport are used here:
- SurfaceWater: closed shallow overland routing on actual terrain bed.
- SoilWaterGrid: pore-capacity-limited infiltration and horizontal diffusion.
- HeatField3D: 3D finite-volume sensible conduction.
- GasSpeciesField3D: 3D passive diffusion and optional MAC advection.
- HeatField3D: optional conservative sensible-energy advection by the same MAC flow,
  only for homogeneous volumetric capacity and matching gas density.

No forced rainfall, radiation, chemical reaction, gas enthalpy, pressure work,
vertical Richards groundwater, fluid/rigid-body reaction force or calibrated
environmental source is invented. The caller advances the authoritative
World clock; this operator only updates a candidate in local spatial cells.
"""
from __future__ import annotations

import math
from collections.abc import Mapping

import numpy as np

from systema.g_ecology.ecohydrology import SoilWaterGrid
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.fluids import SurfaceWater
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.units import G
from systema.t_thermal.surface_vapor_phase import exchange_surface_vapor_phase,phase_inventory


def _budgets(surface, soil, heat, gas):
    water=math.fsum(
        surface[k].volume_m3+soil[k].stored_water_m3+
        soil[k].atmospheric_water_m3 for k in sorted(surface))
    energy=math.fsum(heat[k].energy_j for k in sorted(surface))
    species={}
    if gas is not None:
        for key in sorted(gas):
            for name in gas[key].concentrations:
                species.setdefault(name,[]).append(gas[key].total_moles(name))
    return dict(water_m3=water,sensible_heat_j=energy,
                species_moles={k:math.fsum(v) for k,v in sorted(species.items())})


def _surface_potential(surface, *, density_kg_m3=1000.):
    """Hydrostatic water-column gravitational potential [J], no kinetic owner."""
    return math.fsum(float((
        density_kg_m3*G*cell.dx**2 *
        (cell.terrain*cell.depth+.5*cell.depth**2)).sum())
        for key,cell in sorted(surface.items()))


def integrate_local_region_fields(
    surface: Mapping[tuple[int,int],SurfaceWater],
    soil: Mapping[tuple[int,int],SoilWaterGrid],
    heat: Mapping[tuple[int,int],HeatField3D],
    *, duration_s: float,
    gas: Mapping[tuple[int,int],GasSpeciesField3D] | None = None,
    gas_heat_advection: bool = False,
    thermal_buoyancy: bool = False,
    buoyancy_reference_k: float = 300.,
    water_vapor_phase: bool = False,
    phase_relaxation_s_inv: float = .5,
) -> dict:
    """Closed local operator (transactional, sorted region iteration).

    Caller can Strang-split this around an inter-region face step. Explicit
    local solvers adapt their internal substeps; the inter-region flux solver
    independently enforces its own CFL. Entire operation rolls back on any
    invalid state, positive-potential gain or conservation failure.
    """
    if (not isinstance(surface, Mapping) or not isinstance(soil, Mapping) or
        not isinstance(heat, Mapping) or not surface or
        set(surface) != set(soil) or set(surface) != set(heat) or
        (gas is not None and
         (not isinstance(gas, Mapping) or set(gas) != set(surface)))):
        raise ValueError('local water, heat and optional gas owner keys must match')
    if (type(gas_heat_advection) is not bool or
        type(thermal_buoyancy) is not bool or
        type(water_vapor_phase) is not bool):
        raise ValueError('gas_heat_advection and thermal_buoyancy switches must be bool')
    if thermal_buoyancy and not gas_heat_advection:
        raise ValueError('thermal buoyancy requires gas_heat_advection=True')
    if isinstance(buoyancy_reference_k,(bool,np.bool_)):
        raise ValueError('buoyancy reference Kelvin must be positive and finite')
    try:
        buoyancy_reference_k=float(buoyancy_reference_k)
    except (ValueError,TypeError,OverflowError) as exc:
        raise ValueError('buoyancy reference Kelvin must be positive and finite') from exc
    if not math.isfinite(buoyancy_reference_k) or buoyancy_reference_k<=0:
        raise ValueError('buoyancy reference Kelvin must be positive and finite')
    if water_vapor_phase and gas is None:
        raise ValueError('water vapor phase requires actual H2O gas field owners')
    if gas_heat_advection and gas is None:
        raise ValueError('gas heat advection requires registered gas flow owners')
    if len(surface)>4096:
        raise ValueError('too many in-tile field owners')
    if isinstance(duration_s,(bool,np.bool_)):
        raise ValueError('local transport duration must be finite nonnegative')
    try:
        dt=float(duration_s)
    except (TypeError,ValueError,OverflowError) as exc:
        raise ValueError('local transport duration must be finite nonnegative') from exc
    if not math.isfinite(dt) or dt<0:
        raise ValueError('local transport duration must be finite nonnegative')

    local_s={}
    local_w={}
    local_h={}
    local_g={} if gas is not None else None
    seen_s=set()
    seen_w=set()
    seen_h=set()
    seen_g=set()
    for key in sorted(surface):
        if (not isinstance(key,tuple) or len(key)!=2 or
            any(type(x) is not int or not 0<=x<64 for x in key)):
            raise ValueError('invalid regional coordinate')
        a,b,c=surface[key],soil[key],heat[key]
        if not all((isinstance(a,SurfaceWater),
                    isinstance(b,SoilWaterGrid),isinstance(c,HeatField3D))):
            raise ValueError('invalid local field ownership types')
        if id(a) in seen_s or id(b) in seen_w or id(c) in seen_h:
            raise ValueError('field array owner is aliased across regions')
        seen_s.add(id(a));seen_w.add(id(b));seen_h.add(id(c))
        if (a.depth.shape!=b.water_m3.shape or
            a.depth.shape!=c.temperature.shape[:2] or
            not math.isclose(a.dx,c.dx,rel_tol=1e-12,abs_tol=0.)):
            raise ValueError('local owner grid shape/pitch mismatch')
        if (not np.isfinite(a.depth).all() or
            not np.isfinite(a.terrain).all() or
            (a.depth<0).any() or
            not math.isfinite(float(a.flow_coeff)) or a.flow_coeff<0):
            raise ValueError('invalid surface water for local transport')
        local_s[key]=SurfaceWater(a.depth.copy(),a.terrain.copy(),
                                  a.dx,a.flow_coeff)
        local_w[key]=SoilWaterGrid.from_dict(b.to_dict())
        local_h[key]=HeatField3D.from_dict(c.to_dict())
        if gas is not None:
            d=gas[key]
            if (not isinstance(d,GasSpeciesField3D) or id(d) in seen_g or
                d.shape!=c.temperature.shape or
                not math.isclose(d.dx,c.dx,rel_tol=1e-12,abs_tol=0.)):
                raise ValueError('invalid/aliased local gas owner geometry')
            seen_g.add(id(d))
            local_g[key]=GasSpeciesField3D.from_dict(d.to_dict())

    before=_budgets(local_s,local_w,local_h,local_g)
    phase_before=(phase_inventory(local_s,local_w,local_h,local_g)
                  if water_vapor_phase else None)
    potential_before=_surface_potential(local_s)
    if not math.isfinite(potential_before):
        raise ValueError('local water potential is nonfinite')
    infiltrated=0.
    soil_steps=thermal_steps=gas_steps=0
    gas_flow_solver_steps=0
    gas_flow_regions=0
    buoyancy_flow_regions=0
    buoyancy_peak_vertical_m_s=0.
    unresolved_buoyancy_kinetic_delta_j=0.
    heat_mac_advection_steps=0
    heat_mac_flow_regions=0

    if thermal_buoyancy and (local_g is None or not any(
        g.flow is not None for g in local_g.values())):
        raise ValueError('thermal buoyancy requires a registered MAC gas flow')
    def kinetic_proxy_j(flow):
        # Cell-centered discretization is a DIAGNOSTIC only; available
        # gravitational potential / pressure work is not resolved here.
        ux=.5*(flow.u[1:]+flow.u[:-1])
        vy=.5*(flow.v[:,1:]+flow.v[:,:-1])
        wz=.5*(flow.w[:,:,1:]+flow.w[:,:,:-1])
        return .5*flow.density*flow.dx**3*float(np.sum(ux**2+vy**2+wz**2))

    if dt>0:
        for key in sorted(local_s):
            surface_field=local_s[key]
            soil_field=local_w[key]
            heat_field=local_h[key]
            # Gravity routing and soil infiltration are both paired,
            # owner-preserving changes within the local cell grid.
            surface_field.step(dt)
            infiltrated+=soil_field.infiltrate(surface_field,dt)
            soil_steps+=soil_field.lateral_diffusion(dt,surface_field.dx)
            if (gas_heat_advection and local_g is not None and
                local_g[key].flow is not None):
                flow=local_g[key].flow
                if not np.allclose(heat_field.density,flow.density,
                                   atol=0.,rtol=1e-12):
                    raise ValueError(
                        'gas heat advection requires heat density to match MAC gas flow density')
                if thermal_buoyancy:
                    departure=float(np.max(np.abs(
                        heat_field.temperature-buoyancy_reference_k)))
                    if departure>0.1*buoyancy_reference_k:
                        raise ValueError(
                            'thermal buoyancy outside small-temperature Boussinesq validity range')
                    if departure>0.:
                        before_kinetic=kinetic_proxy_j(flow)
                        peak=flow.apply_boussinesq_buoyancy(
                            heat_field.temperature,dt,
                            reference_k=buoyancy_reference_k)
                        delta=kinetic_proxy_j(flow)-before_kinetic
                        if not math.isfinite(delta) or not math.isfinite(peak):
                            raise ArithmeticError('nonfinite buoyancy MAC kinetic diagnostic')
                        buoyancy_flow_regions+=1
                        buoyancy_peak_vertical_m_s=max(
                            buoyancy_peak_vertical_m_s,abs(peak))
                        unresolved_buoyancy_kinetic_delta_j+=delta
                heat_mac_advection_steps+=heat_field.advect_sensible_heat(
                    flow,dt/2.)
                thermal_steps+=heat_field.step(dt)
                heat_mac_advection_steps+=heat_field.advect_sensible_heat(
                    flow,dt/2.)
                heat_mac_flow_regions+=1
            else:
                thermal_steps+=heat_field.step(dt)
            if local_g is not None:
                gf=local_g[key]
                if gf.flow is not None:
                    # Existing MAC donor-cell finite-volume advection
                    # followed by Fickian mixing. Velocity is a stored
                    # prescribed closed-box field, NOT solved from gas density.
                    gas_flow_solver_steps+=gf.step(gf.flow,dt)
                    gas_flow_regions+=1
                else:
                    for name in sorted(gf.concentrations):
                        concentration, n=gf._diffuse(
                            gf.concentrations[name].copy(),dt)
                        gf.concentrations[name]=concentration
                        gas_steps+=n

    phase_result=None
    if water_vapor_phase:
        phase_result=exchange_surface_vapor_phase(
            local_s,local_h,local_g,duration_s=dt,
            relaxation_s_inv=phase_relaxation_s_inv)
    after=_budgets(local_s,local_w,local_h,local_g)
    phase_after=(phase_inventory(local_s,local_w,local_h,local_g)
                 if water_vapor_phase else None)
    potential_after=_surface_potential(local_s)
    if (not all(math.isfinite(v) for v in (
        before['water_m3'],after['water_m3'],
        before['sensible_heat_j'],after['sensible_heat_j'],
        potential_after)) or
        (not water_vapor_phase and not math.isclose(before['water_m3'],after['water_m3'],
                         rel_tol=2e-12,abs_tol=1e-10)) or
        (not water_vapor_phase and not math.isclose(before['sensible_heat_j'],after['sensible_heat_j'],
                         rel_tol=2e-12,abs_tol=1e-8)) or
        before['species_moles'].keys()!=after['species_moles'].keys() or
        any(not math.isclose(before['species_moles'][s],
                             after['species_moles'][s],
                             rel_tol=2e-12,abs_tol=1e-11)
            for s in before['species_moles']
            if not (water_vapor_phase and s=='H2O')) or
        (water_vapor_phase and (
            not math.isclose(phase_before['total_water_equivalent_m3'],
                             phase_after['total_water_equivalent_m3'],
                             rel_tol=2e-12,abs_tol=1e-11) or
            not math.isclose(phase_before['sensible_plus_latent_j'],
                             phase_after['sensible_plus_latent_j'],
                             rel_tol=2e-12,abs_tol=1e-8))) or
        any(not np.isfinite(a.depth).all() or (a.depth< -1e-12).any()
            for a in local_s.values()) or
        any(not np.isfinite(g.water_m3).all() or
            (g.water_m3< -1e-12).any() or
            (g.water_m3>g.capacity_m3+1e-12).any()
            for g in local_w.values()) or
        any(not np.isfinite(t.temperature).all() or
            (t.temperature<=0).any() for t in local_h.values()) or
        (local_g is not None and
         any(not np.isfinite(conc).all() or (conc< -1e-12).any()
             for grid in local_g.values()
             for conc in grid.concentrations.values()))):
        raise ArithmeticError('local regional field conservation/positivity violated')
    if (not water_vapor_phase and
        potential_after-potential_before>max(
        1e-6,1e-12*max(abs(potential_before),abs(potential_after)))):
        raise ArithmeticError('local surface gravitational potential increased')

    for key in sorted(surface):
        surface[key].depth=local_s[key].depth
        soil[key].water_m3=local_w[key].water_m3
        heat[key].temperature=local_h[key].temperature
        if gas is not None:
            gas[key].concentrations=local_g[key].concentrations
            # Buoyant acceleration mutates the MAC velocity in the private
            # candidate. Commit it with concentrations after all budgets pass.
            gas[key].flow=local_g[key].flow
    return dict(duration_s=dt,
                infiltrated_m3=infiltrated,
                soil_diffusion_substeps=soil_steps,
                heat_substeps=thermal_steps,
                heat_mac_advection_substeps=heat_mac_advection_steps,
                heat_mac_flow_regions=heat_mac_flow_regions,
                buoyancy_mac_regions=buoyancy_flow_regions,
                buoyancy_peak_vertical_m_s=buoyancy_peak_vertical_m_s,
                unresolved_buoyancy_kinetic_delta_j=unresolved_buoyancy_kinetic_delta_j,
                gas_diffusion_substeps=gas_steps,
                gas_mac_advection_diffusion_steps=gas_flow_solver_steps,
                gas_mac_flow_regions=gas_flow_regions,
                closed_budget_before=before,closed_budget_after=after,
                phase_exchange=phase_result,
                phase_combined_before=phase_before,
                phase_combined_after=phase_after,
                unresolved_phase_surface_potential_gain_j=(
                    max(0.,potential_after-potential_before)
                    if water_vapor_phase else 0.),
                potential_before_j=potential_before,
                potential_after_j=potential_after,
                unresolved_gravity_dissipation_j=max(
                    0.,potential_before-potential_after))
