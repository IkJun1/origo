"""Energy-conserving lumped solid/water phase-change contact.

Implicit conductive pair exchange avoids stepping across the 273.15 K latent
plateau. Uses the existing PhaseWater fusion enthalpy reference (relative to
ice at 0 deg C); no vaporization, salt, pressure work or spatial phase front.
"""
from __future__ import annotations

import math
from systema.t_thermal.thermal import PhaseWater, ThermalNode


def exchange_phase_water(node: ThermalNode, water: PhaseWater,
                         conductance_w_k: float, seconds: float,
                         *, body_capacity_j_k: float | None = None) -> float:
    """Exchange q [J] into water; node loses q, exactly conserving pair energy.

    Backward Euler in heat flux: q = G*dt*(T_body_after - T_water_after).
    Because both enthalpy-temperature curves are monotonic, bisection yields
    a unique bounded solution, including the isothermal fusion plateau.
    body_capacity_j_k supports a reactive parcel's condensed+gas heat capacity.
    """
    if not isinstance(node,ThermalNode) or not isinstance(water,PhaseWater):
        raise ValueError('phase contact requires a ThermalNode and PhaseWater')
    cap = float(node.mass*node.heat_capacity if body_capacity_j_k is None else body_capacity_j_k)
    g = float(conductance_w_k)
    dt = float(seconds)
    if (not math.isfinite(cap) or cap <= 0 or not math.isfinite(g) or g < 0
        or not math.isfinite(dt) or dt <= 0 or not math.isfinite(water.mass)
        or water.mass <= 0 or not math.isfinite(water.enthalpy_j)
        or not math.isfinite(node.temp_k) or node.temp_k <= 0
        or not math.isfinite(water.temp_k) or water.temp_k <= 0):
        raise ValueError('invalid phase-contact capacity, temperature, or time')
    if g == 0 or node.temp_k == water.temp_k:
        return 0.
    initial_t = float(node.temp_k)
    initial_h = float(water.enthalpy_j)
    initial_wt = float(water.temp_k)

    def temperature_at(q):
        h = (initial_h + q)/water.mass
        if h < 0:
            return 273.15 + h/2100.
        if h <= 334_000.:
            return 273.15
        return 273.15 + (h-334_000.)/4186.

    # By the comparison principle, heat cannot move farther than the amount
    # needed to bring the body to the water's *initial* temperature.
    bound = cap*(initial_t-initial_wt)
    low,high = (0.,bound) if bound>0 else (bound,0.)
    for _ in range(80):
        mid = (low+high)/2.
        mismatch = mid-g*dt*(initial_t-mid/cap-temperature_at(mid))
        if mismatch>0:
            high=mid
        else:
            low=mid
    q = (low+high)/2.
    node.temp_k=initial_t-q/cap
    water.enthalpy_j=initial_h+q
    return q
