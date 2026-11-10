# v0.54 — occupied-voxel surface force/torque through the B/C interface

BodyPort v2 now allows external forces at a REAL exposed occupied voxel
face, not the broadphase sphere surface. An O(8)-candidate neighborhood
test checks that the point is within an occupied cube AND adjacent to
empty/outside space in at least one face direction. Interior points,
invalid finite coordinates and immovable bodies are rejected BEFORE any
force/torque buffer is mutated. The resulting body-local point is rotated
into world coordinates, where the normal rigid force/torque integration
happens through the existing physical mechanics solver.

The same action path is exposed through the strict, versioned out-of-
process System C protocol. It does NOT create human fingers, actual
grasp/reaction pairs, adhesion, or unreachable-cavity checks. Those
require a real System B hand/actuator and contact solver.
