# System A v0.22 — bounded causal stage tracing and reproducer capture

Opt-in `CoupledSimulator.enable_stage_trace(max_entries, capture_replay)`
enables stage-labeled execution of the regular multi-domain operator
split. Every entry reports the step, responsible domain, dimensional
inventory snapshot and success/failure status. A failure raises
`CouplingStageError(stage, original_error)` with Python exception chaining.

The shared diagnostics only compare finite values within a single owner:
rigid-body mass, kinetic energy, thermal-node energy, surface/soil/
atmospheric water, and plant/atmospheric carbon. Incompatible energy zeroes
are **not** artificially summed to announce global conservation.
Invalid owner arrays are detected at the stage that just mutated them.

`export_stage_trace(path)` writes bounded operator history, the most recent
failure and the optional pre-step JSON snapshot. When replay capture is on,
the snapshot is taken BEFORE any operator is applied. The stored World
snapshot cannot reproduce native solver internal state; this limitation
is recorded explicitly. No automatic global rollback is claimed.
Tracing is disabled by default and does not enter normal simulation snapshots.

Regressions cover real staged simulation, a deliberately injected failure,
invalid numerical values, ring buffer limits, serialization and replay
identity. The full validation runner invokes
`scripts/smoke_stage_diagnostics.py`.

This is an observability feature, not a completed high-fidelity physics
solver, and it does not change final 48 acceptance criteria.
