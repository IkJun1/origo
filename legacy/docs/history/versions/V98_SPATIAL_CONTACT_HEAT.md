# v0.98 — T03 physically collocated 3D contact-heat deposition

The same measured positive per-impulse kinetic loss introduced in v0.97
can now heat **real HeatField3D cells**. This is not a cosmetic heat map:
the authoritative temperature and finite volumetric heat capacity change.

Register one `contact_grid_heat` link per source rigid body:

```python
sim.heat_fields['soil_heat'] = HeatField3D(...)
sim.register_contact_grid_heat(
    'impact_body', 'soil_heat', (63.,63.,-1.), .75)
```

The `origin_xyz` is the world-space minimum corner of heat-grid cell
(0,0,0). Every cell has its actual `HeatField3D.dx` pitch in metres.
On each CPU impact, the contact point is mapped to its containing
axis-aligned 3D cell by floor((point-origin)/dx). No heat is deposited
when a contact is outside the field bounds: its energy fraction remains
unresolved instead of being clamped or teleported to a distant cell.

A body may have both a lumped `ThermalNode` fraction and a grid-heat
fraction. The sum of all participating shares is checked per contact
against the **single same source Joule amount**, which prevents
double-spending even when both rigid participants have links.

All recipients are checked before any mutation. The World event journal
identifies the true contact point, field ID, target grid cell, source
rigid body and transferred Joules; snapshot/restoration persists the
registered mapping. An out-of-range or broken thermal target cannot
commit a successful candidate transaction.

## Verification

```bash
uv run python -m pytest -q tests/test_contact_heat_grid.py
uv run python scripts/validate_contact_heat_grid.py
uv run python scripts/run_validation.py --profile quick
```

This does not infer thermal-cell placement from voxel geometry or
handle moving/rotated/locally adaptive grid origin coordinates.
It is an opt-in fixed, finite physical-volume coupling.
It does not complete T03/T04 final System A acceptance gates.
