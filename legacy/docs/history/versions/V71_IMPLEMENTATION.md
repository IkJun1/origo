# v0.71 — WebGL nature observer physical gripper integration

The shaded localhost WebGL observer now exposes the actual world-space
attachment points of gripper constraints and renders them as finite
3D links. The endpoints are recomputed from the authoritative rigid-body
quaternions and local grasp anchors. This feed is privileged observer
truth and must NOT be passed as a sensory input to System C agents.

In living-gripper mode, four controls can close the gripper, apply
body-local force, release the held object, and replay the deterministic
action journal. Controls are hidden in other scenes. No object is
teleported; movement comes from the reference bidirectional spring.

This remains an abstract single-link reference gripper, not an
anatomically modeled hand or calibrated high-fidelity contact patch.
