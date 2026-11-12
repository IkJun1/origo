# v0.47 — analytic ballistic sphere time-of-impact CCD

Optional \`World.step_mechanics(...,ballistic_ccd=True)\` and
\`CoupledSimulator.step(...,ballistic_ccd=True)\` perform event-driven
continuous contact for **pure rigid spheres in a fixed, flat-ground
scene**. Sphere-sphere relative motion solves the squared-distance
quartic (allowing acceleration against static bodies); sphere-ground
ballistic motion solves the height quadratic. At the FIRST approaching
root, the CPU reference normal/restitution/friction impulse is applied
immediately and subsequent ballistic flight uses the updated velocity.
Fast objects that pass an obstacle between discrete frames no longer
silently tunnel through that obstacle in this supported mode.

The event solver clones the authoritative Body states first and commits
only after all contacts and the finite event budget succeed. Unsupported
external actuators, driven joints, voxels, terrain heightfields, moving
static bodies or unresolved initial penetration explicitly fail without
claiming a correct continuous collision. These restricted scenes can
also run inside copy-on-write \`transactional_step\` with stage trace.

This is TRUE continuous ballistic TOI within its declared geometric
regime; it is **not** a general high-performance CCD engine, moving
mesh/FEM/MPM contact, a multipoint manifold or a strong frictional
resting-body contact solver. Dynamic contact at exact t=0 can require
special treatment for persistent stacks; a bounded contact-event budget
fails rather than hanging. The strict 48 final acceptance gates are
still unmet.
