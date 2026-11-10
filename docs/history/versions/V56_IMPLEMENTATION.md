# v0.56 — body-local motor actions from a separate sensory-only process

Version-3 actions carry \`force_n_local\` and optional
\`force_point_local_m\` rather than world-space \`force_n\`.
The host applies the real current rigid orientation to transform the
LOCAL motor request, verifies physical contact if a surface point is used,
and integrates actual force and torque via Mechanics. V1/V2 remain
supported for backward compatibility but their force is world-referenced
and thus inferior for embodied developmental agents. V3 sends no absolute
position, biome, object IDs, material names or privileged target state.

The example \`examples/agent_forward.py\` is a separate process that only
consumes the existing sensory protocol and emits a bounded local-forward
force. The corresponding full, soil/water/plant/deer/terrain World simulation
steps atomically, conserves its explicitly closed water/carbon budgets,
and records true physical body motion. This is a deliberately untrained
reflex baseline; no claim of human-like intelligence or learned navigation.
