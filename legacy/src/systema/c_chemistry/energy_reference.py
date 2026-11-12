"""Reduced reaction-network chemical potential ledger, not experimental data.

These reference formation-like energies [J/mol] are *fitted* so that every
reaction in the project's finite reference network satisfies

    Q_reaction = U_chemical(reactants) - U_chemical(products).

The WOOD, CH4 and metal oxide potentials are not tabulated standard formation
enthalpies. In particular, the model's methane heat and gaseous H2O species
cannot all match standard thermochemistry. Use this only for conservation in
this reduced reaction model, not for calibrated reaction prediction.
"""
from __future__ import annotations

import math
from systema.c_chemistry.chemistry import REACTIONS, SPECIES
from systema.f_fluids.gas_transport import GasSpeciesField3D
from systema.c_chemistry.reactive_objects import ReactiveObject

# Reference H2O(g) used to choose one of the many possible gauges. The other
# reaction-active values are derived from the toy reaction heat coefficients.
# Set elements to zero; intentionally *not* a physical property database.
CHEMICAL_POTENTIAL_J_MOL = {
    'C': 0., 'O2': 0., 'H2': 0., 'N2': 0., 'Cu': 0., 'Fe': 0.,
    'CO2': -393_500., 'H2O': -241_800., 'CH4': 12_900.,
    'WOOD': -870_000., 'CuO': -246_750., 'Fe2O3': -740_250.,
}


def chemical_energy_moles(moles):
    """Chemical reference energy in Joules for a species->moles mapping."""
    value = 0.
    for species, amount in moles.items():
        if species not in CHEMICAL_POTENTIAL_J_MOL:
            raise ValueError(f'unknown reference energy for {species}')
        if not math.isfinite(float(amount)) or float(amount) < 0:
            raise ValueError('chemical inventory must contain finite nonnegative moles')
        value += float(amount)*CHEMICAL_POTENTIAL_J_MOL[species]
    return value


def chemical_energy_parcel(parcel: ReactiveObject):
    return chemical_energy_moles(parcel.condensed.moles)+chemical_energy_moles(parcel.gas.moles)


def chemical_energy_gas_field(field: GasSpeciesField3D):
    return sum(field.total_moles(s)*CHEMICAL_POTENTIAL_J_MOL[s] for s in field.concentrations)


def validate_reference_reactions(reactions=REACTIONS, tolerance_j_mol=1e-7):
    """Reject any mechanism whose heat doesn't equal chemical potential drop.

    Important when replacing Reactor.reactions: inconsistent heat coefficients
    must not be silently double-counted as new energy.
    """
    if set(CHEMICAL_POTENTIAL_J_MOL) != set(SPECIES):
        raise ValueError('chemical reference potentials must cover every species')
    for reaction in reactions:
        release = chemical_energy_moles(reaction.reagents)-chemical_energy_moles(reaction.products)
        if not math.isclose(release,float(reaction.heat_j_per_mol),abs_tol=tolerance_j_mol,rel_tol=1e-12):
            raise ValueError(f'incompatible reaction reference energy: {reaction.name}')
    return True
