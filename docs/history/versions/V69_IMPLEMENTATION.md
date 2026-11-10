# v0.69 — kinetic energy audit of every CPU contact impulse

All CPU reference collision pathways now measure kinetic energy before
and after their actual impulse resolution: sphere/plane, voxel/plane,
terrain/sphere, terrain/voxel, sphere/sphere and voxel pair contacts.
Positive losses enter contact_dissipation_j. Numerical kinetic gains are
kept separately as contact_numerical_gain_j rather than silently
suppressed. Full rigid translation plus tensor-spin kinetic energy is
included; both counters survive World snapshots and stage diagnostics.

Isolated impact tests verify the expected kinetic accounting and
body-to-body linear momentum without adding artificial external force.

These values are per-impulse reference measurements and DO NOT mean
frictional heat, plastic strain, acoustic radiation or fracture are
already physically apportioned. Penetration corrections and terrain
potential energy changes are outside this narrow kinetic ledger.
