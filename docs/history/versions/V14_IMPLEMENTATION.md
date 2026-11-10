# System A v0.14 — retired reactive gas ownership transfer (2026-11-08)

## Motivation and v0.13 workstation results

User-provided macOS ARM64 validation `verification_results_20261108T025106Z.zip`
(commit `42dab5c8090a65158f65318e53b87885b13f25ed`) showed:
187/187 pytest passed, 11/11 basic and 42/42 advanced numeric checks passed,
13/13 executed jobs passed, 0 failed/timed out/errored. Three optional native
backends (Chrono, Newton, Cantera) were **skipped because not installed**.
No blocking regression was reported in this ZIP.

In v0.13 a solid could disappear while `ReactiveObject` continued to own gas
and chemical energy with no way to transfer that inventory into the surrounding
3D species and temperature fields.

## New opt-in capability

- `CoupledSimulator.release_retired_gas(body_id, cell, species=None, fraction=1.,
  *, source_temperature_k=None)` explicitly transfers a selected portion of
  **gas inventory only** from a retired owner to the owner's previously linked
  MAC gas field/mixture heat field. No rigid body is re-created, and condensed
  residual material is **not** automatically placed in the world.
- Destination `cell` is explicitly chosen and bounds-checked; no invented
  spatial location or automatic plume origin is asserted.
- Gaseous species' molar inventory, `c_v*T` sensible energy and fitted chemical
  reference potential move together. The parcel's retained sensible balance
  decreases by the same energy that the field gains. Cell temperature and its
  composition-dependent heat capacity are updated simultaneously.
- All input, inventory and heat-capacity synchronization checks run **before**
  mutation. When the last physical material disappears, a small stranded sensible
  balance is moved to the destination heat cell rather than discarded.
- New diagnostic counters report transferred moles, sensible Joules and fitted
  reference Joules. `reactive_energy_breakdown()` already includes both owners.
- On retirement, the source temperature is now stored explicitly. Previously
  saved v9 retired records still load, but releasing their gases requires the
  caller to supply `source_temperature_k` because the original condensed heat
  capacity is no longer recoverable from those snapshots.
- Coupled snapshot version **10** reads versions 1–9. The new source
  temperature is validated when loading.
- CLI `uv run python -m systema retired-gas-demo` and the full one-command
  PC validation include this scenario. It transfers the same retained parcel
  in two steps to distinct cells and checks conservation and restart.

## Local verification

- `PYTHONPATH=src uv run --no-project python -m pytest -q tests`: **201 passed**
  (v0.13 baseline 187 + 14 new parameterized regression test cases).
- `scripts/validate_numeric.py`: 11 checks pass.
- `scripts/validate_advanced_numeric.py`: **46 checks pass** (previous 42 + 4).
- `scripts/run_validation.py --skip-native`: **14/14 executed jobs pass**;
  ZIP output generated in `verification_results/`.
- `retired-gas-demo` reports **0 kg**, **0 mol**, and **0 J** transfer ledger
  residuals for its tested closed subsystem; snapshot restart energy residual 0 J.

`--no-project` is used here only to reuse dependencies already installed in the
isolated execution environment. Normal PC command: `uv run python
scripts/run_validation.py`.

## Boundaries, not completed features

This capability does **not** create a generic solid-to-gas phase transition,
solved combustion plume, pressure/density feedback, actual formation enthalpy,
vaporization or globally balanced material graph. The transfer requires an
existing retired parcel, opt-in mixture heat coupling and an explicit finite
local destination. The old gas parcel remains chemically inert after retirement;
its finite gas inventory can now be relocated, not reactivated as a reactor.
Bulk material, ecological state and arbitrary world objects are outside this
subsystem's conservation totals. Neither the 48 strict completion criteria nor
real-world physics fidelity are certified by these tests. Mac v0.14 and native
backends require separate verification.
