# v0.91 — Wind-speed-dependent conservative inter-region 3D sensible-heat mixing

## Exact modeled quantity

The new opt-in `wind_heat_exchange=True` moves ACTUAL Joules between
neighboring `HeatField3D` owners, using the velocity MAGNITUDE of
the already registered `RegionalWindFace` as a reduced-order exchange
speed. It is an **eddy-mixing closure**, not resolved air enthalpy advection.

For identical homogeneous volumetric heat capacity on both sides:

    C_cell = rho * cp * dx^3                          [J/K]
    fraction = dt * abs(wind_face_velocity_m_s) / dx   [dimensionless]
    Q(A -> B) = fraction * C_cell * (T_A - T_B)       [J]

Positive Q transfers sensible energy from A to B and negative Q reverses
it. This is deliberately symmetric under a reversal of wind direction:
wind speed represents heat-exchange intensity, while heat moves from
hot to cold. With any spatially uniform Kelvin temperature, the transfer
is exactly zero regardless of background/reference temperature. This avoids
spurious thermal patterns that an unbalanced cellwise *absolute* enthalpy
wind field would cause.

## Strict numerical/physical boundaries

- Strictly positive, finite Kelvin heat fields and one identical spatial
  volumetric heat capacity across all participating cells/regions.
- Existing signed +X/+Y wind interface geometry and whole-region/Z-layer
  air-volume balance apply. When present, local MAC gas density must match
  the corresponding HeatField3D density.
- Explicit mixing CFL: total thermal exchange fraction per source/donor
  cell must be <= 0.45. If requested, `adaptive_boundary=True` retries
  a *whole coupled World candidate* using smaller steps; partial gas
  transactions or preliminary events never commit.
- A single accepted step preserves global sensible heat [J], positive
  absolute temperature, and paired per-region thermal face entries.
- The existing wind gas-solvers continue separately to conserve actual
  O₂/CO₂ chemical inventories [mol]. These are two physical stock owners
  advanced under the same World clock, not a shadow duplicate ledger.
- Opt-in `trace_face_ledger=True` adds causal
  `wind_heat_exchange` events with source/target/quantity [J] and
  `wind_speed_dependent_heat_exchange_closure` provenance.
- Paged and cold disk regions are reloaded, integrated, and re-archived
  under one atomic checkpoint. Legacy no-wind/no-heat-mode snapshots
  remain bitwise compatible.

## Tests and independent analytical reference

    uv run pytest -q tests/test_inter_region_wind_heat.py
    uv run python scripts/validate_wind_heat_exchange.py
    uv run python scripts/run_validation.py --profile quick

Two equal-capacity adjacent cells obey
`d(Ta-Tb)/dt = -2|u|/dx*(Ta-Tb)`; use
`DeltaT(t)=DeltaT0*exp(-2|u|t/dx)` to verify convergence with 1/2/4/8/16
time steps. Tests also include a uniform 285 K field, heat/oxygen/CO₂/water
budgets, thermal donor-recipient face audits, forced CFL rollback, invalid
material properties, chronological World event history, region order
permutation, cold-disk reactivation and deterministic replay.

## Explicitly unsolved

True inter-region air enthalpy/momentum advection, heat capacity evolution
with moving dry air mass, resolved cellwise air continuity/pressure,
viscous heating, buoyancy gravitational/kinetic total-energy transfer,
latent heat, and reactive gas energy remain incomplete. Therefore this
advances partial T01/W04/F04/I01 but earns no final SA-1.0 gate approval.
