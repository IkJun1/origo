"""Species-dependent sensible thermal transport in a closed incompressible MAC box.

A *stationary, uniform* carrier contributes a background heat capacity per
volume. Tracked species contribute constant-volume molar heat capacities. Their
molar inventory and sensible energy are transported with the same upwind and
Fick fluxes. This does not model compression work, pressure, formation enthalpy,
latent heat, or temperature-dependent cp. Chemical source/sink enthalpy at a
cell boundary must be accounted for by the owner of the transferred material.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import numpy as np
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.t_thermal.heat_field import HeatField3D
from systema.f_fluids.mac_fluid import IncompressibleMAC3D
from systema.c_chemistry.reactive_objects import GASEOUS

# Approximate ideal-gas molar constant-volume heat capacities near ambient T.
# Values are illustrative, not calibrated temperature-dependent polynomials.
MOLAR_CV_J_MOL_K = {
    'N2': 20.8, 'O2': 21.1, 'CO2': 28.5,
    'H2O': 25.2, 'CH4': 27.3, 'H2': 20.4,
}


@dataclass(frozen=True)
class MixtureThermalLink:
    flow_id: str
    heat_field_id: str
    carrier_capacity_j_m3_k: float
    species_cv_j_mol_k: dict[str, float]

    def __post_init__(self):
        carrier = float(self.carrier_capacity_j_m3_k)
        if not math.isfinite(carrier) or carrier <= 0:
            raise ValueError('carrier volumetric heat capacity must be positive and finite')
        if set(self.species_cv_j_mol_k) != set(GASEOUS):
            raise ValueError('thermal capacities required for every supported gaseous species')
        for cp in self.species_cv_j_mol_k.values():
            if not math.isfinite(float(cp)) or float(cp) <= 0:
                raise ValueError('gas molar heat capacity must be positive and finite')
        object.__setattr__(self, 'carrier_capacity_j_m3_k', carrier)
        object.__setattr__(self, 'species_cv_j_mol_k', {s: float(v) for s, v in self.species_cv_j_mol_k.items()})

    def to_dict(self):
        return dict(flow_id=self.flow_id, heat_field_id=self.heat_field_id,
                    carrier_capacity_j_m3_k=self.carrier_capacity_j_m3_k,
                    species_cv_j_mol_k=self.species_cv_j_mol_k)


def mixture_capacity_density(gas: GasSpeciesField3D, link: MixtureThermalLink):
    """Total volumetric sensible heat capacity [J/(m³ K)] at each gas cell."""
    capacity = np.full(gas.shape, link.carrier_capacity_j_m3_k, dtype=float)
    for species, concentration in gas.concentrations.items():
        capacity += link.species_cv_j_mol_k[species] * concentration
    if not np.all(np.isfinite(capacity)) or np.any(capacity <= 0):
        raise FloatingPointError('invalid gas mixture heat capacity')
    return capacity


def transport_mixture_heat(gas: GasSpeciesField3D, heat: HeatField3D,
                           flow: IncompressibleMAC3D, link: MixtureThermalLink,
                           seconds: float):
    """Advect/diffuse species and their sensible energies in one closed update.

    Returns (advection+diffusion substeps, source/sink sensible enthalpy [J]).
    The enthalpy term is the difference between stored heat capacity before
    transport and the capacity calculated from *current* species inventory,
    both at the initial local temperature. It reflects mass exchange since the
    last thermal update; it must NOT be silently called global energy creation.

    Rejections leave all field states unchanged. Requires a divergence-free
    velocity field to represent fixed-volume, constant-density carrier gas.
    """
    if not isinstance(gas, GasSpeciesField3D) or not isinstance(heat, HeatField3D) or not isinstance(flow, IncompressibleMAC3D):
        raise ValueError('incompatible gas/heat/MAC fields')
    if gas.shape != flow.shape or heat.temperature.shape != flow.shape or not np.isclose(gas.dx, flow.dx, rtol=1e-12, atol=0) or not np.isclose(heat.dx, flow.dx, rtol=1e-12, atol=0):
        raise ValueError('gas mixture thermal transport requires aligned grids')
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError('invalid mixture thermal transport duration')
    if flow.max_divergence > 1e-8:
        raise ValueError('mixture thermal transport requires divergence-free MAC velocity')
    if (not np.all(np.isfinite(heat.temperature)) or np.any(heat.temperature <= 0)
            or any(np.any(~np.isfinite(c)) or np.any(c < 0) for c in gas.concentrations.values())):
        raise ValueError('invalid gas or temperature state')

    initial_temperature = heat.temperature.copy()
    volume = gas.cell_volume_m3
    capacity_now = mixture_capacity_density(gas, link)
    source_enthalpy = float(np.sum((capacity_now - heat.density * heat.cp) * initial_temperature) * volume)

    # Fixed background carrier remains a volume-filling incompressible fluid.
    # Only its sensible energy is transported; its capacity does not change.
    carrier_energy = link.carrier_capacity_j_m3_k * initial_temperature
    carrier_after, total_steps = flow.advect_density(carrier_energy, seconds)
    next_species = {}
    next_species_energy = {}
    for species, concentration in gas.concentrations.items():
        molar_cv = link.species_cv_j_mol_k[species]
        moved_moles, n = flow.advect_density(concentration, seconds)
        moved_energy, n2 = flow.advect_density(concentration * molar_cv * initial_temperature, seconds)
        mixed_moles, n3 = gas._diffuse(moved_moles, seconds)
        mixed_energy, n4 = gas._diffuse(moved_energy, seconds)
        next_species[species] = mixed_moles
        next_species_energy[species] = mixed_energy
        total_steps += n+n2+n3+n4
    next_capacity = np.full(flow.shape, link.carrier_capacity_j_m3_k)
    next_energy = carrier_after.copy()
    for name in next_species:
        next_capacity += link.species_cv_j_mol_k[name] * next_species[name]
        next_energy += next_species_energy[name]
    next_temperature = next_energy / next_capacity
    if not np.all(np.isfinite(next_temperature)) or np.any(next_temperature <= 0):
        raise FloatingPointError('mixture thermal transport produced invalid temperature')
    if not np.all(np.isfinite(next_capacity)) or np.any(next_capacity <= 0):
        raise FloatingPointError('mixture thermal transport produced invalid capacity')
    # All computations succeeded; now commit changes together.
    gas.concentrations = next_species
    heat.temperature[:] = next_temperature
    heat.cp[:] = next_capacity / heat.density
    return total_steps, source_enthalpy
