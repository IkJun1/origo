# System A v0.68 — external actuator work versus internal spring energy

Each CPU mechanics integration substep now accumulates two distinct signed
work integrals in Joules: external_load_work_j is the discrete work of
pre-step supplied forces and torques during physical rigid-body travel,
and gravity_work_j is separately the work done by the gravity field.
Spring forces and internal damping are NEVER treated as an external source.
One can now compare K + elastic grasp energy + known dashpot dissipation
against external work in an isolated short, small-step experiment.

World checkpoints store both integrals, so deterministic replay can
diagnose when an energy mismatch begins. CI includes no-gravity,
one-gravity, and body-grasper actuator experiments with small-step
numerical energy residual checks.

Limits: These are DISCRETE integrator work estimates, not an exact
universal energy ledger. Collision impulses, friction, terrain,
thermal/chemical coupling and irreversible geometry changes require
explicit work/heat owners and calibrated integration beyond this narrow
force-pair reference. No realistic metabolic energy source is yet linked
to motor actuation.
