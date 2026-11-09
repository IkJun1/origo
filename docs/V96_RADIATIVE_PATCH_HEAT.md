# v0.96 — T01: conservative diffuse-gray patch radiation

This supplies an **opt-in real heat exchange** between two registered
`HeatField3D` cells. A `RadiativePatchLink` identifies the two equal-area
facing patches, emissivities and a view factor. The user must ensure that
the physical surface geometry and occlusion are appropriate.

For two equal-area diffuse-gray surfaces separated optically according to
the registered view factor, the reduced pair exchange is

```text
Q[J] = sigma * area[m2] * (T_a^4 - T_b^4)[K4] * dt[s]
       / (1/epsilon_a + 1/epsilon_b - 2 + 1/view_factor)
```

A single paired Joule transfer changes the two real 3D heat capacities,
and there is no supplementary energy store. The solver stages all owner
changes, enforces sum(gradQ * dt)/cell_capacity <= 0.9, audits the total
energy and the per-cell directed link ledger, and commits once only on
success. `adaptive_boundary=True` retries CFL-limited steps from the
original World snapshot. The World event journal records real time brackets.

Examples:

```python
from systema.radiative_heat import RadiativePatchLink
link = RadiativePatchLink(
    (0,0),(1,0,0),(1,0),(0,0,0),
    area_m2=0.6,view_factor=0.75,
    emissivity_a=0.8,emissivity_b=0.6)
sim = ActiveRegionFieldWorld(
    world,surface,soil,heat,radiative_links=(link,))
sim.advance(.1,radiative_heat_exchange=True,trace_face_ledger=True)
```

When a region is UNLOADED, the pager/disk runtime first loads its actual
physical heat inventory, performs exactly the same exchange, then restores
the requested residency after atomic closed-budget validation. The heat
link registration survives snapshots, checkpoints and disk restart.

Verification:

```bash
uv run python -m pytest -q tests/test_radiative_heat.py
uv run python scripts/validate_radiative_heat.py
uv run python scripts/run_validation.py --profile quick
```

**Not implemented:** discovery of visible real solid surfaces, view-factor
calculation from arbitrary geometry and occlusion, radiative transport to
a finite outdoor/sky owner, wavelength-dependent emissivity, photon tracing,
unified moving-mesh radiation, or measured material calibration. Thus this
is **T01 partial implementation**; SA-1.0 approval evidence remains 0/48.
