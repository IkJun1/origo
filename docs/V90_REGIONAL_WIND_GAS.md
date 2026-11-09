# v0.90 — Prescribed balanced cross-region wind for real 3D gaseous species (W04/F04 partial)

## What was implemented

`RegionalWindFace` is a persistent, immutable boundary condition with an
adjacent pair of +X / +Y World region coordinates and a 2D signed normal
wind-velocity array [m/s] for the real 3D boundary face cells.

- Positive wind flows region A → B, negative wind B → A.
- Each region and vertical Z stratum must have zero net swept air volume
  [m³/s] over registered interface faces. This is a *coarse*, externally
  prescribed volume-balance condition; it does not solve internal cell-wise
  air pressure, density, or momentum, even when stored local MACs exist.
- Stable upwind finite-volume cell transfers use signed wind speed, donor
  concentration [mol/m³], face area [m²] and dt [s]. The per-cell outgoing
  swept fraction must not exceed 0.9 (CFL). No gas may be negative.
- Only real GasSpeciesField3D chemical inventory is debited/credited.
  There is no second molecule reservoir or manually inferred deposition.
- Each species, region stock change, global mole balance, directed-face
  event summary and checkpoint is checked before a candidate is committed.

## World integration

`ActiveRegionFieldWorld(...,wind_faces=(RegionalWindFace(...),))`
stores the boundary condition in the same authoritative snapshot (optional
key `wind_faces`). Inside a World advance, existing boundary diffusion is
followed by actual prescribed-wind advection. Local field operators, when
enabled, remain symmetrically split around the boundary phase.

World logs can include `wind_gas_species` physical transport events with
donor/recipient region, O₂ or CO₂, amount [mol], simulation time bracket
and provenance. Adaptive CFL refinement retries the entire candidate from
the original World, rejecting failed prospective events. Paged/disk
regions are materialized as needed, then re-archived without losing wind.
Unproven `cull_zero_flux=True` combined with prescribed wind is refused.
Legacy worlds with no wind faces retain their exact prior serialization.

## Quantitative evidence

    uv run pytest -q tests/test_inter_region_wind.py
    uv run python scripts/validate_inter_region_wind.py
    uv run python scripts/run_validation.py --profile quick

One physical interface has opposite signed lanes of equal swept air volume,
carrying O₂ eastward and CO₂ westward. Each lane's donor concentration has
the exact time solution `c(t)=c0*exp(-velocity*t/dx)`. A 1,2,4,8,16 step
study tests convergence, species conservation, water/heat unchanged, World
time and correct positive transport events. A four-region circulatory
network additionally tests order-independence and repeated checkpoints.

## Explicit boundaries

This is not full inter-region incompressible CFD. It is a reduced-order
external forcing of passive chemical species, with no resolved momentum/
pressure, no local cell air-mass state or incompressibility projection at
the shared boundary, and **no wind-driven enthalpy/heat transport**.
Consequently F04/W04/T01/I01 full final acceptance remains pending.
