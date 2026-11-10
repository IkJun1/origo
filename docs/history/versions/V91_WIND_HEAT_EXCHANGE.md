# v0.91 — Wind-strength-driven sensible heat mixing at 3D region faces

## Scientific scope

The v0.90 interface provides an externally prescribed, region/Z balanced
normal wind field. It does not solve cell-wise air pressure or momentum.
Therefore a one-way enthalpy flux would be inconsistent with fixed-volume
heat cells without a compensating, fully resolved air-mass flux.

This feature conservatively mixes **temperature contrast** at each shared
3D face using the magnitude of prescribed wind:

`q = (rho*cp) |u_n| dt dx^2 [(T_a-T_ref)-(T_b-T_ref)]` [J].

The arbitrary gauge reference cancels, so uniform temperatures at any
admissible Kelvin value produce exactly zero artificial heat transfer.
Hot-to-cold transfer direction is based on signed *energy*, which need
not equal the wind's air-flow direction. This is explicitly a symmetric
wind-strength thermal mixing closure, **not** bulk enthalpy advection.

The real authoritative owner is `HeatField3D.temperature` with actual
`density*cp*dx^3` per-cell Joule capacity. Both regions share constant
volumetric heat capacity, gas geometry, and temperature within ±10% of
`wind_heat_reference_k` (default 300 K). Native MAC density, when present,
must match heat density. Unmatched air/solid materials fail closed.

The finite-volume update audits every region's exact Joule stock change,
global energy conservation, positivity and directional event totals.
For each cell, sum(|u_n| dt/dx) over all incident region faces must be ≤0.9
to maintain convex-combination temperature mixing. Violations raise CFL
errors and can be retried by existing adaptive full-World substepping.

## Integration

`ActiveRegionFieldWorld.advance(...,wind_heat_exchange=True)`
enables a separate `boundary['wind_heat']` result in addition to existing
`boundary['wind_gas']`, conduction, diffusion and surface/soil exchange.
With `trace_face_ledger=True`, real heat exchanges appear in the same
World log as `wind_sensible_heat` events with source/destination, time
brackets and positive Joules. `integrated_absolute_flux.wind_sensible_heat_j`
gives the sum of accepted adaptive substep magnitudes.

The opt-in flag is forwarded through `PagedRegionFieldWorld` and
`DiskBackedRegionWorld`; cold-region, restart, registration-order, failed
candidate, invalid material, false temperature and legacy snapshots are
tested without introducing any additional thermal inventory.

## Verification

    uv run pytest -q tests/test_wind_heat_exchange.py
    uv run python scripts/validate_wind_heat_exchange.py
    uv run python scripts/run_validation.py --profile quick

The independent reference for one isolated pair is
`d(T_a-T_b)/dt = -2(|v|/dx)(T_a-T_b)`, giving an analytical exponential.
1,2,4,8,16 explicit substeps are compared to the exact closed-form result.

## Unfinished

Local incompressible MAC wind is **not** yet physically continuous across
chunk boundaries. This exchange is not an inter-region pressure solver,
momentum transfer, density/air-mass accounting or full enthalpy transport.
F04/T01/W04/I01 are partial; all final SA-1.0 gates remain unchecked.
