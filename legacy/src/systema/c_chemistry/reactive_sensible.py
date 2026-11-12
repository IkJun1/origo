"""Opt-in reduced-order sensible-energy exchange at reacting gas boundaries.

The closed *sensible* subsystem consists of a condensed material heat capacity,
a thermally equilibrated gas parcel, and a composition-dependent MAC heat field.
Reaction ``energy_j`` is an external chemical-to-sensible source. Formation
enthalpy, latent heat, pressure work, and spatially resolved gas thermodynamics
are deliberately out of scope. All species fluxes carry c_v * T per mole.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import numpy as np

from systema.t_thermal.mixture_thermal import MixtureThermalLink
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.t_thermal.heat_field import HeatField3D
from systema.c_chemistry.reactive_objects import ReactiveObject


@dataclass(frozen=True)
class ReactiveSensibleLink:
    body_id: str
    flow_id: str
    heat_field_id: str

    def to_dict(self):
        return dict(body_id=self.body_id, flow_id=self.flow_id, heat_field_id=self.heat_field_id)


def parcel_capacity_j_k(parcel: ReactiveObject, solid_cv_j_kg_k: float,
                        mixture_link: MixtureThermalLink, *, allow_empty=False):
    """Condensed heat capacity plus *tracked* gas inventory, at one temperature."""
    value = parcel.condensed.mass_kg * solid_cv_j_kg_k
    for species, mol in parcel.gas.moles.items():
        value += float(mol) * mixture_link.species_cv_j_mol_k[species]
    if not math.isfinite(value) or value < 0 or (value == 0 and not allow_empty):
        raise ValueError('reactive sensible parcel has no valid thermal capacity')
    return value


def transfer_gas_sensible(gas: GasSpeciesField3D, heat: HeatField3D,
                          link: MixtureThermalLink, species: str, cell,
                          moles: float, *, source_temperature_k: float | None = None):
    """Move gas inventory with sensible energy, returning signed field gain [J].

    Positive moles: add to grid at supplied source temperature. Negative moles:
    take from grid at its own cell temperature. For negative requests the actual
    transfer is bounded by inventory and the returned tuple includes signed
    actual moles. Source-side ownership must be updated by the caller. Validate
    before committing both fields so input errors leave the grid unchanged.
    """
    indices = gas._valid_cell(cell)
    gas._validate_species(species)
    mol = float(moles)
    if not math.isfinite(mol):
        raise ValueError('finite signed gas amount required')
    if gas.shape != heat.temperature.shape or not math.isclose(gas.dx, heat.dx, rel_tol=1e-12):
        raise ValueError('misaligned thermal and species fields')
    if not math.isfinite(float(heat.temperature[indices])) or heat.temperature[indices] <= 0:
        raise ValueError('invalid local temperature')
    # Local heat capacity must already agree with the chemical inventory.
    cv = link.species_cv_j_mol_k[species]
    cap_density = link.carrier_capacity_j_m3_k
    for name, concentration in gas.concentrations.items():
        cap_density += float(concentration[indices]) * link.species_cv_j_mol_k[name]
    cap = cap_density * gas.cell_volume_m3
    recorded = float(heat.capacity[indices])
    if not math.isclose(cap, recorded, rel_tol=1e-9, abs_tol=1e-9):
        raise ValueError('heat capacity not synchronized to gas inventory')
    if mol < 0:
        available = (float(gas.concentrations[species][indices]) * gas.cell_volume_m3
                     if species in gas.concentrations else 0.)
        actual = -min(-mol, available)
        source_k = float(heat.temperature[indices])
    else:
        actual = mol
        source_k = float(source_temperature_k) if source_temperature_k is not None else float('nan')
        if not math.isfinite(source_k) or source_k <= 0:
            raise ValueError('positive source temperature required')
    if actual == 0:
        return 0., 0.
    dcap = actual * cv
    energy = dcap * source_k
    new_cap = cap + dcap
    new_temp = (cap * float(heat.temperature[indices]) + energy) / new_cap
    if not math.isfinite(new_temp) or new_temp <= 0 or new_cap <= 0:
        raise ValueError('invalid gas sensible exchange state')
    if actual < 0:
        withdrawn = gas.withdraw(species, indices, -actual)
        if not math.isclose(withdrawn,-actual,rel_tol=1e-10,abs_tol=1e-12):
            raise ArithmeticError('gas withdrawal changed during exchange')
    else:
        gas.deposit(species,indices,actual)
    heat.cp[indices] = new_cap / (float(heat.density[indices])*gas.cell_volume_m3)
    heat.temperature[indices] = new_temp
    return actual, energy
