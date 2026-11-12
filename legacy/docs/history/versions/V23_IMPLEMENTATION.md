# v0.23 — PyChrono native finite terrain collider

The World terrain is now an explicitly generated bounded collision patch in
Chrono 10 NSC. The active-body neighborhood is sampled at 1 m XY spacing;
each cell becomes a fixed, material-aware box column reaching a common base.
Real 3D collision occurs in the actual PyChrono solver (not a fake API).
There is no fallback to a flat floor when terrain is active.

The native runtime rebuilds the patch when a body is too close to the
finite collision extent (including a linear velocity prediction horizon).
The patch has a hard 2304-column cap, preventing accidental giant allocations.
If spread-out active bodies require more columns, integration **fails closed**
and requires scene partitioning. A highly accelerated body can still exceed
a discrete patch in one huge step; use bounded simulation time steps.

Terrain is C1 in the procedural source but has *stepped* native box tops.
This is not exact surface matching, adaptive multi-resolution terrain,
continuous collision detection, deformable soil, erosion or a full-world mesh.

New unit tests verify deterministic column partitions and refusal of a
capability-less backend; a real PyChrono smoke case checks collision, sampled
height residual, callback contact events and patch rebuilding. No final 48
strict acceptance criteria are marked complete merely from this patch.
