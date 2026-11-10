# v0.61 — actual living-world external-agent physical pickup experiment

Run:

    uv run python -m systema living-gripper-demo --steps 20 --out output/living_gripper.json

The experiment starts from the SAME v0.53+ entire 3D world: continuous
heightfield terrain, water infiltration/diffusion/rainfall, plant carbon
growth with rooted collision voxel geometry, force-driven deer metabolism,
regional climate and true RGB sensor. It adds a *dynamically simulated*
abstract actor body at a physically reachable 1 mm air gap from the existing
stone. A version-4 out-of-process, sensory-only reflex command closes
the host-owned, target-identity-free gripper and applies BODY-LOCAL force.
The stone's physical 3D rigid position actually changes in the same
simulation, not a scripted teleport.

Every iteration recomputes actor-bound camera pose, receives only allowed
physical sensors, advances all coupled stages as a copy-on-write candidate
and verifies both water and carbon closed inventories. The final entire
World, grasp link and plant/animal state are checkpointed and checked
against a fresh restore; the report includes actual displacement
measurements and force-link lifetime.

This is an execution-and-conservation demonstration, not evidence of
autonomous human manipulation: the reference gripper is one finite
compliant surface spring, not a tendon-driven multi-link hand and the
agent uses a fixed untrained reflex. External active motor work and
the spring's damping energy need later thermomechanical ownership.
