# v0.55 — out-of-process embodied agent in the same living-world prototype

Run:

    uv run python -m systema living-agent-demo --out output/living_agent.json --steps 8

A new dynamic 70-kg physical \`agent_body\` enters the existing
terrain/water/plant/animal prototype. Each iteration derives a first-person
camera from the ACTUAL actor's world position and orientation, provides only
RGB, acoustic pressure, contact impulse magnitudes, body temperature and
optional BODY-LOCAL proprioception through BodyPort, and lets a separate
subprocess choose a bounded versioned motor/sound action.

The default subprocess is \`examples/agent_zero.py\`: a deliberate baseline
that performs no action. The simulation still advances under physics and
interacting ecology. Every step executes as a copy-on-write candidate with
closed water and carbon budgets. Its result and full checkpoint are saved.

Crucially the mounted camera omits rendering the actor's own enclosing
sphere when its optical center is inside it; it still includes nearby
physical bodies, voxels and terrain. No material labels, exact world pose,
world seed, object IDs or omniscient ecology state cross the agent boundary.

This is System A + sensory/motor API execution, NOT trained System C
developmental intelligence, a detailed System B articulated body,
or a secure OS sandbox for arbitrary agent code.
