# v0.35 — RGB perception now shares physical World terrain

The RGB pinhole \`Camera.render(..., terrain=world.terrain)\` uses signed
heightfield ray marching and bracketed refinement to find the first ground
intersection within an explicitly bounded 80-m ray horizon, compares it to
nearby body sphere hits and shades the exact procedural slope with
soil/rock material labels. Heightfield batch queries reuse globally
seeded lattice nodes without chunk-local seams or reloading effects.
\`BodyPort.observe\` now passes the World-owned terrain instead of the
historical flat \`ground_z\`, so System B/C does not receive an optical
view of a DIFFERENT landscape than the CPU physics/hydrology.

The default flat RGB rendering path retains its historical output, and
a flat 0-amplitude terrain is expected to produce an identical image
within the specified horizon. Sensor output still hides true IDs and
material labels.

This is a CPU bounded ray marcher, not ray-triangle BVH traversal,
volumetric scattering, arbitrary mesh occlusion, actual full-body plant
geometry, shadows or physically-based optics. It can miss sub-step
terrain silhouettes, and the ray distance bound restricts visible
landscape to 80 m. Benchmark before scaling camera resolution or
sensor count. It does not complete the 48 strict criteria.
