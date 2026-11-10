# v0.51 — bounded 3D-DDA accelerated shared voxel optical/audio rays

The camera and geometric audio occlusion retain the same physical
VoxelSolid. For occupied shapes with more than 4096 cells, their ray
traversal automatically switches from O(ray_count x exposed_voxel_count)
oriented-box enumeration to a grid DDA that visits only the cells
traversed by each ray. The method analytically intersects the body's
rotated lattice AABB in local space, then advances through the actual
occupied material grid, preserving per-voxel colors and face normals.
Rays outside the real lattice do not collide with the old broadphase
sphere, and empty cavities remain transparent.

The legacy exhaustive path is retained for small models and serves as
a numerical reference: regression tests compare depth and material
under rotation and random camera rays. A separate per-ray step budget
fails closed for extraordinarily elongated shapes rather than creating
unbounded CPU traversal. This is still a Python CPU reference, not a
BVH ray-tracing GPU, global mesh acceleration structure, participating
media or a physically based camera. Earlier artificial 4096-exposed-
voxel hard failure is replaced by a bounded computational ray budget.
The 48 strict final gates remain unresolved.
