# v0.99 — T03 real gripper dashpot thermalization

## Causal source and thermal receiver

The existing CPU GraspConstraint integrates actual damping power
`damping_n_s_m * radial_velocity^2` within its Mechanics substeps.
The same finite Joules remain owned by the existing cumulative
`Mechanics.grasp_damping_heat_j` source audit.

`Mechanics.last_grasp_damping_j` now identifies the measured source
Joules of **each** gripper for the just-finished CPU time step. It is
ephemeral, not a second durable energy reservoir.

After registering the actual thermal nodes of the grasp's two bodies,
one can opt into:

```python
sim.register_grasp_heat("grasp:actor", fraction_a=.4, fraction_b=.4)
sim.step(.001, mechanics_substeps=2)
```

The credited energy directly raises the two real finite ThermalNode
temperatures; source shares must lie within 0..1 and total at most 1.
The cumulative amount already credited is stored as
`Mechanics.grasp_thermalized_j`, with
`unresolved_grasp_damping_j = grasp_damping_heat_j - grasp_thermalized_j`.

Never add the full damping source plus actual credited heat separately
to a world energy total. For a closed, unpowered, collision-free
grasp spring experiment, check:

```text
(K + elastic)_before
≈ (K + elastic)_after + actual_grasp_heat + unresolved_damping
```

where the explicit force integrator has a finite step-size error.

The actual elastic spring energy released on grasp break or manual
detachment continues to be tracked independently as
`grasp_unresolved_release_energy_j`: it is NOT faked as dashpot heat.

Full multi-body preflight is required before thermal mutation. A
grasp's measured step damping can be paid only once. Released links
are cleaned after their last step. Snapshot restoration preserves
paid energy and registered allocations, including temporarily stale
links after manual release.

## Validation

```bash
uv run pytest -q tests/test_grasp_damping_heat.py
uv run python scripts/validate_grasp_damping_heat.py
uv run python scripts/run_validation.py --profile quick
```

This does not model muscle thermogenesis, motor electrical work or
calibrated heat partition, spatial heat flux within a human hand,
native dynamics, or general T03/T04 acceptance.
