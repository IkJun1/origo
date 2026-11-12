"""Closed, conservative cross-region passive diffusion (finite-volume reference).

A step transfers a tracked scalar inventory between already-defined adjacent
regional compartments. It deliberately does *not* invent local hydrology,
material phase transitions or ecological uptake; only the regional flux ledger
owns this inventory. The caller supplies the well-mixed region volumes and the
physical interface geometry (SI units). The resulting transfers are committed
through the existing dated RegionalFluxLedger, not by editing regional biomass,
soil-water or terrain state.

The scheme is a synchronous explicit finite-volume Fickian flux across each
interface, with an outgoing-conductance CFL bound to guarantee nonnegative
inventories when the graph is closed. Missing regions form no-flux boundaries.
"""
from __future__ import annotations

import math
from collections.abc import Mapping

from systema.w_world.regional_flux import RegionalFluxLedger, Transfer


def _region_id(region: object) -> tuple[int, int]:
    if (not isinstance(region, tuple) or len(region) != 2
            or any(isinstance(i, bool) or not isinstance(i, int) or not 0 <= i < 64
                   for i in region)):
        raise ValueError('region keys must be (x, y) integer pairs within [0, 63]')
    return region


def _finite_positive(value: object, name: str, *, allow_zero: bool = False) -> float:
    if isinstance(value, bool):
        raise ValueError(f'{name} must be a finite physical scalar')
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f'{name} must be a finite physical scalar') from exc
    if not math.isfinite(result) or result < 0 or (result == 0 and not allow_zero):
        raise ValueError(f'{name} must be {"nonnegative" if allow_zero else "positive"} and finite')
    return result


def schedule_passive_diffusion(
    ledger: RegionalFluxLedger,
    *,
    resource: str,
    volumes_m3: Mapping[tuple[int, int], float],
    diffusivity_m2_s: float,
    interface_area_m2: float,
    center_spacing_m: float,
    duration_s: float,
) -> tuple[Transfer, ...]:
    """Stage a single conservative diffusive step for the *current ledger day*.

    c = inventory/volume; interface rate J [inventory/s] = (D A / L) (c_a-c_b).
    Positive J sends inventory a->b and negative J sends b->a. Every edge
    uses the initial state, so iteration order cannot affect the result. Only
    four-neighbor faces among supplied compartments are active.

    Raises ValueError before modifying the ledger on invalid input, unstable
    explicit time steps, pending transfers due this day, or duplicate IDs.
    Call ``ledger.catch_up(ledger.current_day + 1)`` to commit the staged
    movements; staged transfers and balances survive normal ledger snapshots.
    Subsequent days must be planned *after* committing previous due transfers.

    This reference is passive Fick diffusion with uniform D and interface
    geometry: NOT Darcy groundwater, compressible air, advection, heat flux
    or a replacement for a spatially resolved 3D solver.
    """
    if not isinstance(ledger, RegionalFluxLedger):
        raise TypeError('ledger must be a RegionalFluxLedger')
    if not isinstance(resource, str) or not resource or any(c in resource for c in '\n\r'):
        raise ValueError('resource must be a nonempty single-line identifier')
    if not isinstance(volumes_m3, Mapping) or not volumes_m3:
        raise ValueError('at least one compartment volume is required')
    diffusivity = _finite_positive(diffusivity_m2_s, 'diffusivity', allow_zero=True)
    area = _finite_positive(interface_area_m2, 'interface area')
    spacing = _finite_positive(center_spacing_m, 'center spacing')
    duration = _finite_positive(duration_s, 'duration')
    conductance = diffusivity * area / spacing
    if not math.isfinite(conductance):
        raise ValueError('interface conductance overflow')

    volumes: dict[tuple[int, int], float] = {}
    inventory: dict[tuple[int, int], float] = {}
    for key, volume in volumes_m3.items():
        region = _region_id(key)
        v = _finite_positive(volume, f'volume at {region}')
        raw = ledger.balances.get(region, {}).get(resource, 0.)
        m = _finite_positive(raw, f'{resource} at {region}', allow_zero=True)
        if not math.isfinite(m / v):
            raise ValueError('nonfinite regional concentration')
        volumes[region] = v
        inventory[region] = m

    # Previously dated receipts can affect the donor balance. Do not silently
    # schedule against a balance that is already reserved for this ledger day.
    if any(t.day <= ledger.current_day for t in ledger.pending):
        raise ValueError('commit existing due transfers before scheduling diffusion')

    edges: list[tuple[tuple[int, int], tuple[int, int]]] = []
    out_conductance = {key: 0. for key in volumes}
    for a in sorted(volumes):
        for b in ((a[0] + 1, a[1]), (a[0], a[1] + 1)):
            if b in volumes:
                edges.append((a, b))
                out_conductance[a] += conductance
                out_conductance[b] += conductance

    # Explicit monotone CFL: dt * sum(G_face) / V_cell <= 0.95.
    # Independent of observed concentrations; works even near an empty cell.
    for region, g_sum in out_conductance.items():
        if g_sum and (duration * (g_sum / volumes[region]) > .95 + 1e-12):
            raise ValueError(f'explicit diffusion CFL limit exceeded at {region}; reduce duration')

    outgoing = {key: 0. for key in volumes}
    proposed: list[tuple[tuple[int, int], tuple[int, int], float]] = []
    for a, b in edges:
        delta_c = inventory[a] / volumes[a] - inventory[b] / volumes[b]
        transfer = duration * conductance * abs(delta_c)
        if not math.isfinite(transfer):
            raise ValueError('diffusion transfer overflow')
        if transfer == 0.:
            continue
        source, target = (a, b) if delta_c > 0 else (b, a)
        outgoing[source] += transfer
        proposed.append((source, target, transfer))

    for region, sent in outgoing.items():
        if not math.isfinite(sent) or sent > inventory[region] + 1e-12 * max(1., inventory[region]):
            raise ValueError(f'diffusion would overdraw {resource} at {region}')

    # Atomic planning: duplicates, invalid IDs and any other plan errors must
    # leave the caller's pending list unchanged. Commit only after all pass.
    staged = RegionalFluxLedger.from_dict(ledger.to_dict())
    new_transfers: list[Transfer] = []
    for source, target, quantity in proposed:
        a, b = sorted((source, target))
        identifier = (f'passive-diffusion-v1:{resource}:{ledger.current_day}:'
                      f'{a[0]},{a[1]}-{b[0]},{b[1]}')
        new_transfers.append(staged.plan(source, target, resource,
                                         quantity, ledger.current_day, identifier))
    ledger.pending.extend(new_transfers)
    return tuple(new_transfers)