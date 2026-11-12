# v0.36 — occupied-voxel RGB perception shares world geometry

The CPU RGB camera now performs finite ray intersections against exposed,
oriented, occupied cubes in registered `VoxelSolid` bodies. This uses the same
solid material labels, `Body.position` and `Body.orientation` that drive
mechanical contacts, fracture, wear, save and restore. A registered solid is
NEVER silently visualized as the enclosing sphere. Non-voxel bodies retain the
legacy sphere model. Image depth competition handles overlapping bodies and
terrain with the nearest hit; individual material colors are shaded using
their local surface normals and current light.

`BodyPort.observe` forwards `world.geometry` so B/C receive raw RGB with
physical occupancy changes after tool wear or fracture, without object
identities, material names or ground-truth voxel labels.

A hard exposed-surface budget (4096 cubes) refuses a scene the reference CPU
raycaster cannot handle economically; production-scale visualization needs
spatial acceleration, mesh LOD and a graphics backend. No arbitrary mesh,
global illumination, BRDF, transparent materials, participating media,
biological anatomy or realistic cameras are claimed. The strict final
48 criteria remain unchanged.
