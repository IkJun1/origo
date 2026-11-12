# v0.67 — Explicit grasp damping-energy bookkeeping and unresolved release

The compliant gripper used viscous damping to remove rigid kinetic and
spring potential energy without recording a corresponding sink. The
CPU solver now accumulates a separate nonnegative **grasp_damping_heat_j**
reservoir from the physically dissipative radial dashpot rate
c*(v_relative dot unit_contact_axis)^2*dt. If the instantaneous spring+
dashpot force is capped, the dissipative contribution is scaled by
the same force limit; detached links do not continue accumulating heat.
This is distinct from actual temperature of any solid or fluid, and
is not yet distributed through heat-conduction owners.

A user's explicit release, a body removal, or a failed/broken grasp
can discard positive stored spring energy. The solver records that
energy in grasp_unresolved_release_energy_j rather than silently
pretending it was converted to heat. Both quantities survive the
authoritative World checkpoint and deterministic replay. Diagnostics
expose elastic storage, damping reservoir and unresolved release
separately. An isolated free-space passive-damping numerical test checks
the approximate small-time-step closure of K+U+Q.

This still does not close ALL of System A thermal energy or add
conservation for motor work, collisions, chemical bonds or phases.
