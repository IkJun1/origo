# System A v0.20 — finite soil water and conservative individual-plant ecology

## New executable path

- `SoilWaterGrid` holds physically dimensional soil pore capacity and water
  (m3/cell), supports donor-limited infiltration from the exact same
  `SurfaceWater` grid and keeps water from disappearing on infiltration.
- `PlantPopulation` is a separate finite-carbon ecology subsystem with
  explicitly identified individual plants and ground-anchored world locations.
  Atmospheric carbon is debited for initial biomass and photosynthetic growth,
  respiration returns carbon to the atmosphere. Root water uptake is debited
  from soil and credited to an atmospheric water ledger as transpiration.
- The `CoupledSimulator` operator split is opt-in: water routing, soil
  infiltration and individual plant resource exchange, with accumulation in
  distinct diagnostics; snapshots use schema 11 (load supports v1-v10).
- The system models two conserved owners (water volume and carbon mass).
  Transpiration does not create or destroy water; photosynthesis does not
  create carbon from nowhere. No ungrounded universal mass conservation claim.

## Tests

Unit regressions check closed water/carbon budgets, saturating reservoirs,
bad-input preflight and failure with no inventory mutation, deterministic
snapshot replay, legacy compatibility and exact terrain anchoring. Full runner
adds `scripts/smoke_ecohydrology.py`.

## Limits and future integration

- These reference rates have **no experimental calibration**. The separate
  `Ecology` aggregate remains a different owner and is deliberately NOT
  updated as if plant individual biomass were the same inventory.
- Plant morphology/growth geometry, root mechanics, soil nutrient uptake,
  groundwater outflow, rainfall mass injection and gas-phase CO2 chemistry
  coupling are **not** implemented. Soil and plants require enabling both
  explicitly. The world continues to support the original aggregate ecology.
- Ecosystem realism, world-wide species lifecycle and 48 strict final
  criteria cannot be inferred from these conservation tests.
