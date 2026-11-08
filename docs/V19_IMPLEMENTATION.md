# System A v0.19 — shared continuous terrain for mechanics, water and ecology

## Scope

Opt-in seeded, globally sampled C1 heightfield shared by all 128 m
regions and their boundaries. The terrain is sampled without creating a
8192 x 8192 m full memory-resident grid. It supplies height, analytic
slope/normal and soil/rock material. The CPU reference sphere and oriented
boundary-voxel contact paths use the same terrain query, with friction
from sampled material; no fallback spherical collision for voxel bodies.

SurfaceWater can register a local closed conservative basin directly from
the shared heightfield at cell centers. Existing buoyancy uses the same
sampled bed through its established water-origin convention. World and
CoupledSimulator snapshots preserve the terrain configuration, sampled bed
and water depth. Background regions sample the *same* procedural terrain at
their center for regional topographic metadata, independent of visit order.

## Safety / boundaries

- Legacy flat-world behavior remains default, unmodified.
- Chrono native stepping with non-flat terrain is explicitly rejected; it
  requires a real native terrain collider, never an implicit flat floor.
- Contacts are one-point, discrete CPU reference contacts against the local
  tangent plane, not continuous collision detection, a curved manifold
  exact collision algorithm, frictional soil mechanics or deformable ground.
- No rainfall mass source, infiltration, erosion or landscape evolution is
  synthesized. Closed-domain water conservation holds for SurfaceWater,
  but this alone does not validate real flood dynamics.
- Biome and individual vegetation physics are still not implemented; regional
  terrain metadata is now based on the same ground geometry.
- The 12-domain / 48-final-criterion completion gate is unchanged.

## Tests

New `tests/test_terrain_world.py` covers seamless regional boundaries,
analytic gradients, deterministic regeneration, round-trip snapshots,
CPU sphere/voxel terrain collision, native fail-closed rejection, hydrology
bed alignment, water mass conservation and invalid-input rollback.
`scripts/smoke_terrain_world.py` is included in the full validation runner.
Native/CI results must be inspected before claiming validation passed.
