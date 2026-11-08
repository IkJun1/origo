# v0.59 — bounded force-pair grasp constraints in CPU rigid mechanics

The real CPU \`Mechanics\` solver now supports a finite-stiffness,
finite-damping \`GraspConstraint\` between TWO rigid bodies at distinct
body-local surface anchors. At each numerical substep both anchor positions
and tangential velocities are computed from actual body poses; internal
spring-damper forces have exactly opposite signs, creating equal/opposite
linear momentum changes and lever-arm torques. The constraint has a
stability preflight bound and deterministic force/extension failure releases.
Constraints are serialized, replayed and removed when a linked body retires.

The World API \`attach_grasp\` refuses out-of-range anchors, nonexistent
physical surfaces, distant objects and static actors. Exposed material
voxels are checked using occupied external/void faces, never the
broadphase sphere. A grasped body's material topology is protected against
untracked voxel removal, fracture and split until its constraints have
been explicitly released. Native Chrono transfer fails closed until
a true native equivalent is implemented.

This is a COMPLIANT SPRING joining two local points, NOT a rigid 6-DoF
weld, fully articulated hand, tendon-driven grasp, frictional force closure,
haptic/tactile sensor, or globally stable nonlinear contact solve.
Even when linear momentum is conserved, external gravity, damping and
contact dissipate kinetic energy: internal potential/dissipation are not
yet a full thermal owner. Realistic friction/gripping and System B
anatomy remain outside this research reference.
