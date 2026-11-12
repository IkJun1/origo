# v0.95 — W03 identity-normalized World state digest

A diagnostic SHA-256 is available as
`world.canonical_state_digest()` and
`canonical_world_state_digest(world.to_dict())`.

It sorts **only** rigid bodies by unique persistent ID and lazily created
regions by (x,y) identity. It preserves every floating-point value and
all time-sensitive sequences: journal events, joint/grasp order and
acoustic events. Invalid/duplicate body or region keys fail closed.

The existing raw checkpoint hash used in PrototypeTimeline is left
unchanged: tamper-evident replay and strict schema round-trip continue
to check exact serialized bytes / exact canonical JSON.

## Reproduction

```bash
uv run pytest -q tests/test_state_digest.py
uv run python scripts/run_validation.py --profile quick
```

## Limits

Equivalent canonical hashes show equal stored physical *states* modulo
body and region insertion order. They **do not** certify identical future
contact resolution order, cross-platform bitwise determinism or any
of the 48 quantitative SA-1.0 final acceptance gates.
