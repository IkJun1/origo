# v0.94 — Open World boundary crossing events (W04)

A CPU body is permitted to leave or re-enter the fixed logical
64 × 64 chunks of 128 m each. The previous per-substep chunk log
silently discarded any transition involving an out-of-bounds endpoint.

`World.advance` now emits `body_world_boundary_transition` with
`boundary_kind='exit' | 'entry'`. `from_region`/`to_region` is null
for the outside endpoint. Observed physical step brackets are preserved
and `spatial_precision='endpoint_only_unresolved_boundary'` prevents
calling an unobserved edge hit a measured collision.

This **does not** implement solid world boundaries, reflect a body,
clip its position, preserve ownership in an unknown external region,
or solve continuous collision detection.

## Reproduction

```bash
uv run pytest -q tests/test_world_region_crossing_events.py
uv run python scripts/run_validation.py --profile quick
```

The tests confirm exit, re-entry, initial-outside entry,
snapshot/restart, monotone time brackets, and absence of invented
events for ordinary in-bounds motion. W01/W04 final gates stay open.
