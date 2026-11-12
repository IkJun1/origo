"""Conservative reduced-order evaporation/condensation between REAL World owners.

Water changes phase between SurfaceWater.depth [m] and the first vertical
layer of GasSpeciesField3D.concentrations['H2O'] [mol/m3]. HeatField3D loses
or gains the associated latent energy. There is NO independent vapor store.

The conserved budgets are
    liquid_water_m3 + H2O_mol * M_H2O / rho_liquid  [m3 equiv]
    sensible_heat_J + H2O_mol * M_H2O * L_v          [J].
This is a fixed-latent-heat saturation-relaxation closure, not a detailed
molecular evaporation boundary layer, compressible moist-air CFD, or cloud
microphysics. Its thermodynamic range is deliberately restricted.
"""
from __future__ import annotations

from collections.abc import Mapping
import math
import numpy as np

from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.fluids import SurfaceWater
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.g_ecology.ecohydrology import SoilWaterGrid


MOLAR_MASS_H2O_KG_MOL=0.01801528
LIQUID_WATER_DENSITY_KG_M3=1000.
LATENT_HEAT_J_KG=2_450_000.
LATENT_HEAT_J_MOL=MOLAR_MASS_H2O_KG_MOL*LATENT_HEAT_J_KG
SATURATION_MIN_K=273.15
SATURATION_MAX_K=323.15
IDEAL_GAS_R_J_MOL_K=8.31446261815324


def saturation_h2o_mol_m3(temperature_k):
    """Magnus approximate water vapor saturation (273.15..323.15 K).

    The empirical saturation pressure is only defined in this restricted
    temperature window; no reduced-pressure or boiling extrapolation.
    """
    t=np.asarray(temperature_k,dtype=float)
    if (not np.isfinite(t).all() or
        (t<SATURATION_MIN_K).any() or (t>SATURATION_MAX_K).any()):
        raise ValueError('water phase saturation temperature outside supported range')
    c=t-273.15
    pressure=610.94*np.exp(17.625*c/(c+243.04))
    return pressure/(IDEAL_GAS_R_J_MOL_K*t)


def phase_inventory(surface, soil, heat, gas):
    """Unified water/energy inventory; neither reservoir is duplicated."""
    liquid=math.fsum(
        surface[k].volume_m3+soil[k].stored_water_m3+
        soil[k].atmospheric_water_m3 for k in sorted(surface))
    steam=math.fsum(gas[k].total_moles('H2O') for k in sorted(gas))
    sensible=math.fsum(heat[k].energy_j for k in sorted(heat))
    return dict(
        liquid_water_m3=liquid,
        steam_moles=steam,
        sensible_heat_j=sensible,
        total_water_equivalent_m3=liquid+
            steam*MOLAR_MASS_H2O_KG_MOL/LIQUID_WATER_DENSITY_KG_M3,
        sensible_plus_latent_j=sensible+steam*LATENT_HEAT_J_MOL)


def exchange_surface_vapor_phase(
    surfaces: Mapping[tuple[int,int],SurfaceWater],
    heats: Mapping[tuple[int,int],HeatField3D],
    gases: Mapping[tuple[int,int],GasSpeciesField3D],
    *,duration_s:float,relaxation_s_inv:float=.5,
) -> dict:
    """Atomic evaporation (+mol) or condensation (-mol) at z=0.

    Explicit relaxation CFL is <=0.9. Equilibrium target at temperature
    T uses ideal-gas H2O saturation and Magnus vapor pressure, capped by
    liquid supply, vapor supply, and sensible heat above the allowed
    temperature limits. All candidates commit only after conservation.
    """
    if isinstance(duration_s,(bool,np.bool_)) or isinstance(
            relaxation_s_inv,(bool,np.bool_)):
        raise ValueError('phase duration/rate must be finite nonnegative')
    try:
        dt=float(duration_s);rate=float(relaxation_s_inv)
    except (ValueError,TypeError,OverflowError) as exc:
        raise ValueError('phase duration/rate must be finite nonnegative') from exc
    if not math.isfinite(dt) or dt<0 or not math.isfinite(rate) or rate<0:
        raise ValueError('phase duration/rate must be finite nonnegative')
    f=dt*rate
    if f>.9+1e-12:
        raise ValueError('water vapor phase CFL exceeded')
    if (not isinstance(surfaces,Mapping) or not surfaces or len(surfaces)>4096 or
        not isinstance(heats,Mapping) or not isinstance(gases,Mapping) or
        set(surfaces)!=set(heats) or set(surfaces)!=set(gases)):
        raise ValueError('phase owners must register matching surface/heat/gas regions')

    staged_surface={};staged_heat={};staged_vapor={}
    new_moles=[];emitted=[];condensed=[]
    region_changes=[]
    before_liquid=[];after_liquid=[]
    before_steam=[];after_steam=[]
    before_heat=[];after_heat=[]
    keys=sorted(surfaces)
    for key in keys:
        surface,heat,gas=surfaces[key],heats[key],gases[key]
        if (not isinstance(surface,SurfaceWater) or
            not isinstance(heat,HeatField3D) or
            not isinstance(gas,GasSpeciesField3D) or
            'H2O' not in gas.concentrations or
            gas.shape!=heat.temperature.shape or
            surface.depth.shape!=heat.temperature.shape[:2] or
            not math.isclose(surface.dx,heat.dx,rel_tol=1e-12) or
            not math.isclose(heat.dx,gas.dx,rel_tol=1e-12)):
            raise ValueError('phase requires aligned real surface, heat and H2O gas owners')
        d=surface.depth.copy()
        temp=heat.temperature.copy()
        vapor=gas.concentrations['H2O'].copy()
        cap=heat.capacity.copy()
        if (not np.isfinite(d).all() or not np.isfinite(temp).all() or
            not np.isfinite(vapor).all() or not np.isfinite(cap).all() or
            (d<0).any() or (vapor<0).any() or (cap<=0).any()):
            raise ValueError('phase field stock is invalid or nonfinite')
        top=temp[:,:,0]
        if (top<SATURATION_MIN_K).any() or (top>SATURATION_MAX_K).any():
            raise ValueError('phase surface temperature outside supported range')
        old_liquid=float(d.sum()*surface.dx**2)
        old_vapor=float(vapor.sum()*gas.dx**3)
        old_heat=float((temp*cap).sum())
        before_liquid.append(old_liquid)
        before_steam.append(old_vapor)
        before_heat.append(old_heat)
        target=saturation_h2o_mol_m3(top)
        mol_per_cell=f*(target-vapor[:,:,0])*gas.dx**3
        liquid_supply=d*surface.dx**2*LIQUID_WATER_DENSITY_KG_M3/MOLAR_MASS_H2O_KG_MOL
        vapor_supply=vapor[:,:,0]*gas.dx**3
        cool_budget=np.maximum(0.,(top-SATURATION_MIN_K)*cap[:,:,0]/LATENT_HEAT_J_MOL)
        warm_budget=np.maximum(0.,(SATURATION_MAX_K-top)*cap[:,:,0]/LATENT_HEAT_J_MOL)
        change=np.where(
            mol_per_cell>=0.,
            np.minimum(np.minimum(mol_per_cell,liquid_supply),cool_budget),
            -np.minimum(np.minimum(-mol_per_cell,vapor_supply),warm_budget))
        new_depth=d-change*MOLAR_MASS_H2O_KG_MOL/(
            LIQUID_WATER_DENSITY_KG_M3*surface.dx**2)
        new_vapor=vapor.copy()
        new_vapor[:,:,0]+=change/gas.dx**3
        new_temp=temp.copy()
        new_temp[:,:,0]-=change*LATENT_HEAT_J_MOL/cap[:,:,0]
        if (not np.isfinite(new_depth).all() or not np.isfinite(new_vapor).all()
            or not np.isfinite(new_temp).all() or
            (new_depth< -1e-12).any() or (new_vapor< -1e-12).any() or
            (new_temp<=0).any()):
            raise ArithmeticError('phase transfer produced negative physical stock')
        new_l=float(new_depth.sum()*surface.dx**2)
        new_v=float(new_vapor.sum()*gas.dx**3)
        new_e=float((new_temp*cap).sum())
        after_liquid.append(new_l)
        after_steam.append(new_v)
        after_heat.append(new_e)
        staged_surface[key]=new_depth
        staged_vapor[key]=new_vapor
        staged_heat[key]=new_temp
        new_moles.append(float(change.sum()))
        emitted.append(float(np.maximum(change,0.).sum()))
        condensed.append(float(np.maximum(-change,0.).sum()))
        region_changes.append(dict(region=list(key),
            net_vaporized_moles=float(change.sum()),
            evaporated_moles=float(np.maximum(change,0.).sum()),
            condensed_moles=float(np.maximum(-change,0.).sum()),
            latent_energy_to_vapor_j=float(change.sum())*LATENT_HEAT_J_MOL))
        water_before=old_liquid+old_vapor*MOLAR_MASS_H2O_KG_MOL/LIQUID_WATER_DENSITY_KG_M3
        water_after=new_l+new_v*MOLAR_MASS_H2O_KG_MOL/LIQUID_WATER_DENSITY_KG_M3
        energy_before=old_heat+old_vapor*LATENT_HEAT_J_MOL
        energy_after=new_e+new_v*LATENT_HEAT_J_MOL
        if (not math.isclose(water_before,water_after,rel_tol=2e-12,abs_tol=1e-11) or
            not math.isclose(energy_before,energy_after,rel_tol=2e-12,abs_tol=1e-8)):
            raise ArithmeticError('regional phase water/latent energy budget failed')
    before_total_liquid=math.fsum(before_liquid)
    after_total_liquid=math.fsum(after_liquid)
    before_total_vapor=math.fsum(before_steam)
    after_total_vapor=math.fsum(after_steam)
    before_total_heat=math.fsum(before_heat)
    after_total_heat=math.fsum(after_heat)
    before_water=before_total_liquid+before_total_vapor*MOLAR_MASS_H2O_KG_MOL/LIQUID_WATER_DENSITY_KG_M3
    after_water=after_total_liquid+after_total_vapor*MOLAR_MASS_H2O_KG_MOL/LIQUID_WATER_DENSITY_KG_M3
    before_energy=before_total_heat+before_total_vapor*LATENT_HEAT_J_MOL
    after_energy=after_total_heat+after_total_vapor*LATENT_HEAT_J_MOL
    if (not math.isclose(before_water,after_water,rel_tol=2e-12,abs_tol=1e-11) or
        not math.isclose(before_energy,after_energy,rel_tol=2e-12,abs_tol=1e-8)):
        raise ArithmeticError('global phase water/latent energy budget failed')
    # The only physical update; before it every owner was unchanged.
    for key in keys:
        surfaces[key].depth[:]=staged_surface[key]
        heats[key].temperature[:]=staged_heat[key]
        gases[key].concentrations['H2O'][:]=staged_vapor[key]
    return dict(
        net_vaporized_moles=math.fsum(new_moles),
        evaporated_moles=math.fsum(emitted),
        condensed_moles=math.fsum(condensed),
        latent_energy_to_vapor_j=math.fsum(new_moles)*LATENT_HEAT_J_MOL,
        total_water_equivalent_before_m3=before_water,
        total_water_equivalent_after_m3=after_water,
        sensible_plus_latent_before_j=before_energy,
        sensible_plus_latent_after_j=after_energy,
        source_model='restricted_ideal_gas_saturation_relaxation',
        region_changes=region_changes)
