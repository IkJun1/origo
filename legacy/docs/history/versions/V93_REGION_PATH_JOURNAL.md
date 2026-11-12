# v0.93 — W04 bounded multi-chunk body path journal

## Implementation

`World.advance` now records each ordered 128 m boundary crossed by the
straight chord connecting the **measured** planar positions at the start/end
of a CPU physics substep. It no longer silently journals a direct long jump
over intervening logical chunks. Grid-corner ties step diagonally (no
fictional side tile). No field owner changes are made from the journal.

Each transition preserves the original real World substep time bracket:
`observed_interval_start_s`, `observed_interval_end_s`,
`time_precision='physics_substep_bracket'`. New
`estimated_chord_fraction` is the dimensionless spatial line parameter
and `spatial_precision='endpoint_straight_chord_estimate'` explicitly
declares the estimate. It is NOT an accurate timestamp or collision TOI.

## Reproduction

```bash
uv run pytest -q tests/test_world_region_crossing_events.py
uv run pytest -q tests/test_region_residency.py
uv run python scripts/run_validation.py --profile quick
```

Tests cover long single-substep jumps, reverse and oblique chords,
grid corners and endpoints, deterministic two-body order and
snapshot/restart equivalence.

## Limitations

Unknown curved paths, collision-induced direction changes and a body
departing and returning to one region in one substep are unobservable.
The method is an endpoint interpolation only, not continuous collision
detection or full world/path collision, and does not establish native
engine rollback, exact boundary ownership physics or W04 final acceptance.
