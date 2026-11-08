# v0.52 — real 3D sun-line occlusion influences finite plant carbon

Opt-in SunlightBoundary specifies a bounded direct solar direction and the
fraction of diffuse light that remains when an individual plant is geometrically
shadowed. Actual World solid sphere bodies and material-bearing VoxelSolids
occlude sun rays by the same physical shapes used for RGB and acoustic
visibility. Procedural terrain can also block a sunline; sparse local plants
without a registered body remain carbon owners, not invented obstacle meshes.

PlantPopulation.step receives validated per-plant geometry-derived illumination
scalars. A shadow reduces assimilation from the FINITE atmospheric carbon
reservoir, while respiration and soil-water-to-atmosphere transpiration remain
closed. Own registered plant colliders do not self-shadow. Individual shadows
can be compared through checkpoint, deterministic replay and carbon budgets.

The sun direction is externally prescribed, not inferred from day/night,
geolocation or astronomical solar geometry. This is one hard geometric
visibility ray per plant, with a diffuse fraction approximation; neither
actual canopy radiative transfer, plant leaf area, color spectral response,
multiple reflections nor daily energy/thermal budgets are modeled.
The original 48 strict completion gates remain unmet.
