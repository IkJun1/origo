# System A v0.3 — verification feedback implementation

## Changes

1. Applied workstation `fixes.patch` (original baseline `f9c36e3`): PyChrono Bullet collision-system initialization; Chrono contact settling smoke assertion; quaternion orientation preserved when exporting GLB; rotated-body regression test.
2. Added `systema.agent_boundary`: a versioned JSON-lines protocol that serializes RGB, audio pressure, contact impulses and body temperature, without world references or semantic truth labels. Strict action schema, bounded forces and sounds, finite-value validation, and timeout handling. Host owns `BodyPort` and world state; the agent runs as a child process.
3. Added a runnable sample agent `examples/agent_zero.py`, `python -m systema agent-demo --steps 10`, and six new tests including malformed actions, rejected hidden-state requests, out-of-process roundtrip, timeout, and sound/force application.

## Tested locally

- `PYTHONPATH=src python -m pytest -q tests`: **84 passed** (Python 3.13 Linux CPU environment).
- `PYTHONPATH=src python -m systema agent-demo --steps 10`: **PASS**; 10 host-agent round trips; world time 0.083333 s.
- PyChrono 10, Newton 1.7, Cantera, preCICE **not re-executed here**. Their workstation results belong to the separately supplied verification ZIP. The Chrono/GLB fixes have local unit-test coverage where available, but native Chrono needs workstation revalidation.

## Scope and limitations

- **NOT a security sandbox**. The agent subprocess receives no world reference through the protocol, but filesystem access, network access, shared Python installation, process inspection, etc. are not restricted by this library. For untrusted C agents, run in a restricted container/OS account with filesystem/network controls.
- `BodyPort` remains a privileged host-side object with `world` access. Never give it to System C. The host uses `AgentProcess`/`observe_and_act` to cross the boundary.
- The current sample motor action is an externally applied 3D force, not anatomically realistic skeletal/muscular control. System B must define actual motor interfaces and sensory organs later.
- Existing reduced-order fluid/solid/chemistry models are not upgraded to full high-fidelity coupled solvers in this patch. Do not mark those requirements as completed.

## Workstation revalidation requested

1. Re-run `python scripts/smoke_optional_backends.py --backend chrono` in the known-good PyChrono environment; record collision count and final sphere height.
2. Run `python -m pytest -q tests` including `tests/test_agent_boundary.py` and rotated GLB export.
3. Run `python -m systema agent-demo --steps 100` and inspect output JSON.
4. Run agent subprocess under a restricted OS account/container before treating C as untrusted.
5. Retain native engine integration and conservation-law checks from `request.md`.
