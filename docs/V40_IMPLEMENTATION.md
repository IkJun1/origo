# v0.40 — locally conservative saturated-pore diffusion

The existing `SoilWaterGrid` now optionally routes pore water between
neighbors on its two horizontal axes, using a **finite conservative flux**
between saturation fractions. The face capacity uses the lesser neighboring
pore volume; explicit time integration is subcycled to Courant <=0.2 to
maintain nonnegative donors and bounded receiving cell capacities. Zero-flux
exterior boundaries prevent water from leaving the model via a hidden sink.
The total volume is checked before committing the new grid.

Surface infiltration, lateral soil routing, plant root water uptake,
transpiration and finite atmospheric precipitation/evaporation run on
the same `CoupledSimulator` clock and use one closed water budget. Long
timestep requests requiring more than 10,000 explicit substeps fail
before any local soil state mutation. Old snapshots without the optional
hydraulic diffusivity remain compatible.

This is a **reduced saturation diffusion proxy**, not 3D variably saturated
Richards flow, Darcy pressure/matric potential, fully physical groundwater
or nutrient advection. Pore and ground mechanical deformation and
soil/plant root biomechanics remain future work. The strict 48 final
acceptance criteria remain open.
