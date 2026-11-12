# v0.88 — Conservative 3D gas-carried sensible heat (T01/F04 partial)

Opt-in `gas_heat_advection=True` enables existing
`HeatField3D.advect_sensible_heat` on the *same persistent MAC velocity*
already carrying O2/CO2 within `GasSpeciesField3D`. There is no shadow
thermal inventory or second World clock.

The local operator applies half-duration conservative 3D MAC heat advection,
full-duration 3D thermal conduction, then another half advection. Molecules
move on that same prescribed velocity using the gas species operator.

Enforced domain: closed walls, divergence-free 3D MAC field, matching gas
and heat density, and uniform volumetric heat capacity. Any violation
rejects the complete candidate before changing World time, soil, water,
temperature, gas, or event log.

The explicit option is forwarded through ActiveRegionFieldWorld,
PagedRegionFieldWorld and DiskBackedRegionWorld, and requires
`local_transport=True`. Unproven combinations with cull_zero_flux
are rejected. Old snapshots remain valid: the new switch defaults off.

Validation:

    uv run pytest -q tests/test_local_gas_heat_advection.py
    uv run python scripts/validate_gas_heat_advection.py
    uv run python scripts/run_validation.py --profile quick

The analytical benchmark uses expm(Q*t) for a four-cell closed MAC vortex.
2/4/8/16 time refinements must converge while absolute Kelvin, total
thermal J and O2/CO2 mol remain valid. Cold disk snapshots and resumed
World logs must agree with continuous all-resident reference execution.

Limit: one-way *prescribed* incompressible flow. No pressure work,
viscous heating, compressibility, variable gas density, species enthalpy,
inter-region bulk wind, or fully coupled climate/CFD is implemented.
SA-1.0 final gates T01/F04/I01 remain unchecked.