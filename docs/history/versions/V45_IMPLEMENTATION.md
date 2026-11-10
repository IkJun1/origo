# v0.45 — finite seasonal snow accumulation and thaw

The local water cycle now optionally owns one identified 2D snow-water-
equivalent field. Precipitation from the finite atmospheric reservoir is
routed into snow at ambient temperatures below 273.15 K, otherwise to
SurfaceWater. Warming melts available snow, cell by cell, at a declared
degree-day rate and credits precisely that water to the same local
surface grid. Soil, surface, atmosphere and snow contribute to a shared
total-water budget in the transaction and stage diagnostics. Closed
water volume is checked through actual climate/snow/soil/plant steps.

Snow has a declared separate physical dry bulk density; a C1 interpolated
surface height derived from water equivalent is added to the same World
terrain that drives CPU ground normals/material, water-bed height,
photorealistic-*unclaimed* RGB camera, GLB geometry and plant-root
anchoring. Native cached terrain refuses dynamic snow. Existing snapshots
without snow remain compatible.

Important boundaries: Snowfall/phase energy is driven by an EXTERNAL
prescribed temperature, NOT by conserving a coupled atmosphere/ice/water
enthalpy or physically validated radiation/latent heat. Snow compaction,
avalanche/snowpack mechanics, alpine wind redistribution, snow-covered
solid bodies, albedo-feedback weather and sublimation are not implemented.
The model is an explicit simplified *mass-conserving* seasonal reference;
strict 48 final gates remain open.
