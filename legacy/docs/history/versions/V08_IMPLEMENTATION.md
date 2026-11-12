# System A v0.8 — spatial oxygen feedback and localized reaction heat (2026-11-08)

## Motivation and scope

The uploaded **v0.7 workstation ZIP** (`verification_results_20261108T012011Z.zip`, Git SHA `370551d`) reported **127/127 pytest passed, 15/15 advanced numeric checks, 8/8 executed validation commands passed**; optional Chrono/Newton/Cantera were not installed. No blocking fault was identified. Following the agreed implementation-first plan, v0.8 extends the local reaction/transport/heat exchange model.

**This is an explicitly reduced-order coupled parcel model, not resolved 3D combustion, atmospheric dynamics, or validated thermal-fluid chemistry.**

## New implemented components

1. `GasSpeciesField3D.withdraw(species, cell, requested_mol)` transfers at most the **actual per-cell inventory** to another owner, without negative concentrations. The caller becomes responsible for the transferred mole inventory. It complements the previous `deposit` API.
2. `CoupledSimulator.link_reactive_oxygen(body_id, fluid_id, cell, max_moles_per_s)` transfers at most `rate × dt` O₂ from the registered gas field to a local `ReactiveObject` before its chemical step. Unused imported O₂ is **returned to the same cell before advection/diffusion**; only the oxygen consumed remains removed from the field. Link is optional, and the legacy parcel-resident O₂ behavior is unchanged unless configured. A single oxygen-supply link per body is supported.
3. `HeatField3D.add_cell_heat_j(cell, joules)` injects/removes *sensible* heat at one cell while validating finite temperatures and indices.
4. `CoupledSimulator.link_reaction_heat(body_id, field_id, cell, fraction)` sends the specified fraction of reaction heat to a local 3D heat cell; the rest goes to the lumped body's thermal state. This adds a localized heat source, **not** heat advected by the MAC gas velocity.
5. Chemically consumed O₂, reaction gas products and reaction heat are linked during one operator-split chemistry step, with diagnostics for gross oxygen uptake, net spatial O₂ consumption, and heat sent to the grid. Depleted structural bodies release their live oxygen/heat/gas links to permit snapshot restoration.
6. Coupled snapshot **v4**, with backward loading of v1/v2/v3; the existing v0.7 gas and thermal workflows remain supported.
7. `advanced-demo` now demonstrates a finite spatial oxygen inventory, O₂ drawdown, released CO₂/H₂O, and localized heat injection. `validate_advanced_numeric.py` has five new contract checks.

### Usage example

```python
# After a reactive object, MAC flow and gas field have been registered:
gas = sim.gas_fields['air']
gas.deposit('O2', (1, 1, 1), 0.03)   # explicit finite initial inventory, mol
sim.link_reactive_oxygen('wood', 'air', (1, 1, 1), max_moles_per_s=0.2)
sim.link_reactive_gas('wood', 'air', (1, 1, 1))  # outgoing CO2/H2O
# After a compatible HeatField3D has been registered:
sim.link_reaction_heat('wood', 'thermal_air', (1, 1, 1), fraction=0.4)
sim.step(0.1)
```

**Conservation domains:** transfer of species from the gas grid to/from a chemical parcel conserves the tracked **moles, elements and chemical species mass**. Reaction heat is split between two defined sensible-heat destinations; the generated heat is not added to both. Existing chemistry uses a reduced balanced reaction network. These checks **do not establish global energy conservation**: changing condensed structural mass, ambient heat transfer, transported gas enthalpy, pressure work and other physical channels are not yet handled by a unified energy ledger.

## Actual verification

Local CPU environment, `PYTHONPATH=src uv run --no-project ...` (uses preinstalled dependencies because network access is unavailable):

- `pytest`: **138 passed** (127 prior + 11 new oxygen/heat lifecycle tests)
- Advanced numerical checks: **20/20 passed** (15 previous + 5 spatial O₂ and heat-source checks)
- Basic numerical checks and existing 10 scenarios: pass
- `advanced-demo`: spatial oxygen consumption and local heat injected; reactive system mass balanced
- One-command validation (8 executed tasks): pass; native Chrono/Newton/Cantera skipped locally

PC revalidation on macOS, actual native engines, realistic combustion experiments, and large-grid profiling remain unperformed.

## Explicit limitations and remaining targets

- **Manual fixed-cell** assignment for O₂ exchange, product deposition and reaction heat; no moving-surface or voxel face flux integration.
- `max_moles_per_s` is a *user-supplied* transfer cap, not a reaction-diffusion surface flux derived from material geometry or chemistry. Results depend on spatial resolution and timestep.
- Flow remains closed, single-phase and constant-density; chemical concentrations do not change flow momentum, pressure or buoyancy.
- No distributed gas-phase reaction, flame front, heat advection in the flowing gas, radiating plume, ash/smoke droplets, boundary inflow or realistic wood pyrolysis model.
- Global sensible + chemical + latent energy conservation across geometry changes is not yet addressed, and the solver does not roll back after all classes of numerical failure.
- This update **does not complete any of the 48 final criteria**. It advances the partial criteria: chemical transport/reaction coupling, 3D heat-source coupling, local material accounting.

## Recommended next engineering priority

Move beyond single-cell chemical exchange: define shared spatial geometry and cell-occupancy ownership for **surface reaction flux**, then implement physically tracked gas thermal energy / heat advection and material/pressure feedback. Before claiming full energy conservation, add one unified, scoped, auditable energy and enthalpy ledger and establish convergence benchmarks.
