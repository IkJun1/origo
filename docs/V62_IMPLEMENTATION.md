# v0.62 — interactive gripper in the full living-world observer

The loopback-only operator server now supports a living-gripper scene.
This is the existing terrain, rainfall, soil, growing plants, physical
animal and carbon ledger world plus a dynamic spherical actor starting
with a real graspable stone nearby. Operator buttons issue identity-free
grip close/open, a body-local actuator force, and time stepping. Only
the ACTOR receives an external motor impulse; the stone moves through
the mechanically equal-and-opposite spring contact.

Every living-world command goes through a copy-on-write
PrototypeTimeline. The new grip and local-force actions are recorded
with the whole World snapshot before/after hash, checked for closed
water/carbon drift, and fully replayable with the existing observer
POST /api/replay interface. GET /api/state exposes attached constraints
only to the privileged localhost observer, never to a System C process.

Run:
    uv run python -m systema serve --scene living-gripper --port 8765

Limitations: 3D rigid spring links are NOT hand articulation, multi-point
force closure or true soft contact. No native Chrono grasp adapter exists
and such worlds explicitly refuse a backend change. A localhost debug
observer is not a hardened remotely accessible service.
