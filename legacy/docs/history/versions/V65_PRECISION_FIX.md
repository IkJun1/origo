# v0.65 contact surface floating-point tolerance repair

The first v0.65 CI found that the shared two-agent voxel could not be
grasped even by its first actor. The true ray contact was exactly on
the negative Y cube face, but after subtracting world positions around
64 m its float coordinate became -0.10000000000000142 instead of -0.1.
The exposed voxel face validator floored the index BEFORE applying its
face tolerance, so the valid boundary candidate cell was never visited.

The validator now snaps ray coordinates to exact grid planes ONLY when
their distance is within its already documented very small tolerance.
It then enumerates both adjacent candidate cells and still checks the
exact exposed occupied face. This is not a permissive bounding-sphere
fallback, and points beyond tolerance still fail. Added paired +/- face
regression tests and kept the actual two-agent test unchanged.
