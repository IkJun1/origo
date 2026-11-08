# v0.43 — conservative finite sediment, mobile terrain and common sensors

The World terrain now optionally owns a **finite, named mobile sediment
inventory**. It has soil/loose-bed sediment and suspended particulate
reservoirs, a dry bulk density, explicit rates for approximate slope-driven
entrainment and settling, and donor-limited advection reusing **the actual
face volume fluxes from SurfaceWater**. Closed boundaries prevent sediment
from leaving without an explicit transfer, and before/after total dry mass
is checked before the working arrays are committed. The initial geologic
substrate is immutable and is NOT an infinite source of erodible matter.

Bed stock is rendered as a C1 smoothstep-interpolated elevation *proxy*
over the finite material volume grid; conservation of finite-volume sediment
is exact to tolerances, but the smoothed geometric surface integral does not
exactly equal the cell inventory. World scalar height, batched RGB ray
marching, collision contact heights, soil/hydrology sampled bed, GLB export
and plant root anchoring all see the same evolving terrain. Mobile
inventory is serialized ONCE under World.terrain and included in the
transactional closed-budget checks; old world snapshots are compatible.
The native Chrono terrain adapter rejects moving soil for now rather than
using a stale collision tile.

This is not turbulent sediment entrainment, geomorphologic Exner/FSI,
granular plasticity, suspended particle collision, or coupled weathered
solid FEM; the rate law is explicitly a reduced reference approximation.
The world water column is not yet displaced conservatively by sediment bed
motion and no geomechanical load relaxation is modeled. The original 48
strict final acceptance criteria remain unmet.
