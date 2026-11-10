# v0.72 (proposed) — Conservative passive region-boundary diffusion

`src/systema/region_transport.py` adds explicit, physically dimensioned 4-neighbor
cross-region **passive tracer** exchange atop the existing `RegionalFluxLedger`.
Each caller provides a finite regional compartment volume (m³), scalar
inventory, constant diffusivity (m²/s), interface area (m²), center distance
(m), and duration (s). It computes simultaneous face fluxes using Fick's law,
`q = D * A / L * (c_left - c_right) * dt`, with `c = inventory / volume`.
It refuses an unstable step at `dt * sum(D*A/L) / V > 0.95`. An isolated
region or missing neighbor is a closed/no-flux boundary. Iteration and input
insertion order cannot alter the deterministic transfer plan.

Planning is atomic (nothing mutates if any proposed edge fails validation),
and **does not** directly modify inventories. Dated transfers are committed
with the existing `ledger.catch_up(ledger.current_day + 1)` path, preserving
IDs, rollback semantics and snapshot/replay. The caller must commit existing
due transfers before using an already-reserved day. Test cases exercise
numerical Fick flux, three-way flow, conservation, CFL safety, invalid inputs,
no-flux boundaries, and snapshot round trips.

**Scientific boundaries:** this is a well-mixed *passive inventory* testbed, not
a calculated Darcy groundwater flow, reactive chemical/thermal exchange,
regional ecosystem biomass transfer, or 3D CFD. It does not automatically
couple `Region.ecology`, weather, sediment or locally owned gas/heat fields.
No global mass/energy closure, real-world calibration, or 48-gate completion
is claimed. Future work must connect explicit physical source/sink ownership,
terrain gradients/pressure, and cross-chunk interface dimensions before using
it to model actual world hydrology.

## Ledger conservation and robustness fixes

The existing regional ledger previously accepted tiny floating-point overdraws
under its tolerance but then credited the entire requested amount while clipping
the source to zero: this minted inventory. It now credits only the actual debit.
Seeding and receiving an inventory that would overflow to infinity reject
transactionally. A zero transfer from an unseeded source is well-defined.

Locally: 16 focused tests passed, plus 200 randomized 4x4 closed-grid checks.
Repository-wide GitHub CI must pass before considering integration complete.
## World integration

`World.schedule_region_diffusion(...)` now takes the same explicit SI
parameters, reconciles previously scheduled regional transfers to the
current world calendar day on a **candidate ledger**, and plans the new
step atomically before replacing the ledger's internal fields. It retains
the existing ledger object identity. A rejected future due transfer,
unstable step or malformed input leaves the full World snapshot unchanged.
World-level tests cover day-by-day transport, failure rollback,
serialization/replay and observer visit order. This is an explicit opt-in
operation and does not modify hydrology, ecology or thermal owners.

## Persistent clock validation

`World.advance` and `World.advance_calendar` now reject nonfinite,
negative and overflowing durations before changing the World. Calendar
advances require whole days; physics timesteps must be finite and positive.
The active-physics >2,000,000-substep safety gate remains in place and
rejects oversized requests before partial stepping. New regressions
confirm unchanged snapshots after invalid input, safe zero-time advances
and normal positive progress. This is a correctness guard, **not** a claim
that long-range ecological simulation has been solved.
