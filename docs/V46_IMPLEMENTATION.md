# v0.46 — physically local actuation and optional vestibular feedback

The System A/C \`BodyPort\` now supports applying a world-force vector to
a **body-local rigid sphere surface point**. The point must be within a
5% tolerance of the actual sphere radius; force-at-point produces torque
through the existing CPU rigid-body inertia update. Unbounded point
coordinates and unsupported voxel surface proxies are refused, so agents
cannot apply arbitrarily distant torques by supplying a fabricated world
coordinate. Static bodies cannot actuate.

The sensor path has an opt-in **local** angular-velocity gyroscope and
graviception direction, derived from the actual rotating rigid body.
World position, orientation quaternion, seed, materials, IDs and target
coordinates are not exposed. The optional values are appended to the
raw observation protocol without changing its default v1 form.

Protocol **v2**, in parallel with strict v1, adds the sole optional
\`force_point_local_m\` key. Both validate magnitudes and schema BEFORE
changing the world; the host rejects out-of-surface local points.
The existing v1 agent process and examples remain compatible.

These are ideal bias-free graviception/gyro observations and idealized
force-at-point actuation, NOT anatomical muscle force transmission,
joint proprioceptors, tactile surface fields, inertial sensor drift,
energy-debited muscles or learned motor control. No training labels or
semantic world truth are added, and the 48 strict final gates remain.
