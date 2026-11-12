# v0.60 — physically reachable abstract gripper, no privileged target IDs

A version-4 System C action adds \`grip\` = close|hold|open while retaining
finite BODY-LOCAL centre-of-mass force and optional sound. Target identifiers,
world coordinates, material composition and global omniscient state are
NEVER available as a control argument. A host-owned spherical actuator uses
its own surface normal and ray-casts up to 15 cm into the SAME actual World
sphere/occupied voxel geometry as optical vision. The nearest reachable
surface becomes a spring-grasp target, with validated local anchors on
both physical bodies. A ray that only hits a fictitious bounding sphere
cannot cause attachment. Release simply removes the physical constraint.

The executable \`python -m systema.gripper_demo\` launches a real, separate
sensor-only subprocess \`examples/agent_grip.py\`, advances the world's
actual rigid CPU forces and collisions, and checks the near object is
carried along by a force-pair constraint. No language, object class
information or identity leaks across the subprocess action boundary.

This is an abstract, physically limited gripper belonging to a SPHERE
ACTOR. The target-selection computation is host-only. It is not a
kinematic articulated human hand, full surface contact patch, friction
cone, haptic force feedback, muscle tendon actuation or a learned policy.
A future System B hand must replace this benchmark actuator.
