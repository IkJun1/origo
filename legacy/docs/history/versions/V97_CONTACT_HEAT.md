# v0.97 — T03: measured impulse loss to physical body heat

The CPU Mechanics collision solver now records the positive decrease of
translational plus rotational kinetic energy for **each** contact impulse
as `Contact.dissipated_energy_j`. Any numerical energy gain stays in
`Mechanics.contact_numerical_gain_j` and cannot be used as a heat source.

Call `CoupledSimulator.register_contact_heat(body_id,fraction)` after
registering an existing body's `ThermalNode`. The fraction of measured
contact loss moves to that body's actual finite mass×heat-capacity stock.
Both registered fractions must sum to <=1 for any shared two-body contact.
Unallocated loss remains `unresolved_contact_dissipation_j`.

The cumulative `contact_dissipation_j` is the original full measured
loss. The new `contact_thermalized_j` measures the amount of that
loss **already credited to thermal energy**, not an additional reservoir.
Never add full contact dissipation and credited heat as separate energies.
For an isolated elastic/no-external-work source experiment, verify:

```text
kinetic_before + body_heat_before =
    kinetic_after + body_heat_after + unresolved_contact_dissipation
```

The transfer applies once after CPU Mechanics and before erosion, with
full heat owner validation and persistent `contact_heat_transfer` events
carrying involved identities, point, Joules and World step time bracket.

The opt-in coupling rejects current native contact observation and
ballistic CCD, which lack the measured per-impulse energy source.
The explicit user-supplied heat fractions are not calibrated material
partition coefficients. Contact with ground can heat the moving body,
but **ground heat ownership is not implemented**. Damage, sound and
plastic deformation are still unresolved energy destinations.

Verification:

```bash
uv run pytest -q tests/test_contact_heat_transfer.py
uv run python scripts/validate_contact_heat.py
uv run python scripts/run_validation.py --profile quick
```

The final T03/T04 acceptance gates are not approved by this limited
closed-body reference benchmark.
