# v0.92 — Closed real liquid-water ↔ H₂O gas ↔ latent sensible-energy transfer

## Scope and state owners

An opt-in `water_vapor_phase=True` phase operator exchanges actual liquid
volume in `SurfaceWater.depth` with actual vapor molecules in the first
z layer of `GasSpeciesField3D.concentrations['H2O']`. The corresponding
latent J are transferred to/from the existing HeatField3D thermal energy;
no independent water, vapor, or latent-energy shadow stock is introduced.

Fundamental conversion units:

- Liquid H₂O density = 1000 kg/m³, H₂O molar mass = 0.01801528 kg/mol
- Fixed vaporization enthalpy L_v = 2,450,000 J/kg
- Magnus equilibrium vapor pressure used only between 273.15 and 323.15 K
- Relaxation fraction f=dt·rate ∈[0,0.9], zero if no liquid/available heat
- Evaporation consumes sensible Joules and adds vapor; condensation does
  the reverse, subject to physical liquid/vapor and temperature limits.

### Conserved combined inventories

`liquid_volume_m3 + vapor_moles * M_H2O / density_water`

`HeatField3D.energy_j + vapor_moles * M_H2O * L_v`

Individual liquid/H₂O or sensible/latent components are **not** expected
to remain constant during a phase change. The local and paged World
budgets were extended only when the explicit opt-in is enabled, while
unaffected species (e.g., O₂/CO₂) remain independently mole-conservative.

## World & disk integration

`ActiveRegionFieldWorld.advance(...,local_transport=True,
water_vapor_phase=True,phase_relaxation_s_inv=.5)`

places the phase exchange inside its local half-step→region boundary→
local half-step operator, with conservative gas H₂O and water/thermal
transport between the halves. All owner changes, including phase-region
events in the authoritative World log when `trace_face_ledger=True`,
are committed only after every full candidate step passes.

Paged/disk cold regions are integrated and repacked with the same checks.
Nonzero phase activity forbids unsafe zero-interface culling. Old
snapshots and default physics are unchanged unless opted in.

## Tests

    uv run pytest -q tests/test_surface_vapor_phase.py
    uv run python scripts/validate_phase_change.py
    uv run python scripts/run_validation.py --profile quick

Checks cover evaporation cooling, condensation heating, finite dry-water
stock, inability to invent vapor, invalid humidity and temperature, CFL
retry/rollback, water-equivalent & sensible-plus-latent budgets, observed
World-time interval, deterministic disk replay and 128-step reference
temporal convergence.

## Limits

Not a physically calibrated atmosphere, cloud nucleation, rainfall,
radiative transfer or thermal-chemistry equilibrium solver. Gas density is
not recomputed from vapor moles, nor is exact vapor gravitational potential
or pressure work included in the total energy. Any positive surface gravity
energy from condensation is reported as unresolved rather than claimed
as a closed kinetic or thermal ledger. SA-1.0 full gates remain open.
