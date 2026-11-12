# v0.58 — deterministic observer action log and isolated replay

New \`PrototypeTimeline\` records bounded, explicit operator actions:
\`step\`, \`force\`, \`goal\`, \`engrave\` and \`sound\`. Every action is
first evaluated on a cloned full \`CoupledSimulator\`; the original
authoritative world is swapped only after success. It verifies finite
state/closed owner budgets and stores a SHA-256 canonical snapshot digest
for each BEFORE and AFTER state. A failed action keeps the original
world and records a bounded diagnostic rather than a corrupt partial edit.

\`timeline.replay()\` reconstructs the initial snapshot and executes
exactly the same action sequence, checking every individual digest and
the final world state. Divergence is attributed to a precise journal
entry. The local observer exposes \`GET /api/history\` and
\`POST /api/replay\`, while in-memory restore/reset start a new recording
epoch. No untrusted client-provided filesystem paths or snapshots can
be loaded through HTTP.

Run the executable demonstration:

    uv run python -m systema timeline-demo --out output/prototype_timeline.json
    uv run python -m systema serve --scene living --port 8765

The JSON action journal is explicitly an observer/debug artifact, not
input to a learning System C process. SHA-256 protects equality against
accidental drift; it does not provide a signed/authenticated audit chain
against a malicious filesystem owner. This is deterministic CPU
reference simulation, not long-run validated real-world fidelity.
