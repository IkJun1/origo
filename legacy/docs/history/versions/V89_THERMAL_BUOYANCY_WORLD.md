# v0.89 — Small-perturbation thermal buoyancy in authoritative 3D MAC gas flow

Opt-in `thermal_buoyancy=True`, together with
`gas_heat_advection=True, local_transport=True`, now couples actual
3D cell temperature into the stored MAC air velocity using the existing
discrete Boussinesq buoyancy and pressure-projection solver. The resulting
divergence-free flow transports both real O2/CO2 inventories and the
existing heat field's sensible energy. Flow is committed with the same
World clock and stored gas owner; a failed solver cannot leak a trial flow.

The input reference temperature `buoyancy_reference_k` defaults to 300K
and must be finite/positive. To keep Boussinesq's linear density
approximation valid, any cell deviating by more than 10% of reference
temperature is rejected. Heat density must still match the gas MAC
fluid density, and volumetric heat capacity must be homogeneous.

**Energy honesty:** The heat energy J and species molecule inventory
remain closed, but this model does *not* debit the gravitational available
potential energy for buoyancy work and does not resolve viscosity or
compressible pressure work. A separate field reports an unresolved,
cell-centered MAC kinetic-energy delta J as a diagnostic, not an
authoritative closed total-energy balance. Full T04 and F01 approval
is not earned by this partial natural-convection approximation.

    uv run pytest -q tests/test_thermal_buoyancy_world.py
    uv run python scripts/validate_thermal_buoyancy.py
    uv run python scripts/run_validation.py --profile quick

The benchmark advances a 2x2x2 hot spot on the persisted World with
2/4/8/16 steps and compares against a 32-step reference. It records
velocity divergence, temperature/oxygen trajectory errors, finite
local sensible heat and gas mol budgets, and unresolved kinetic work.
Disk-cold-region reload, corrupt/off-domain input and pressure-solver
failure injection are tested. This is not a calibrated weather model.
