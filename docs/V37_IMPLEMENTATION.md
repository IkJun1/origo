# v0.37 — consistent 3D GLB terrain and per-material voxel meshes

`export_glb` now uses a bounded triangulated sample of the SAME continuous
`World.terrain` heightfield as hydrology, mechanics and the RGB sensor.
When terrain is disabled, it preserves the previous flat rectangular base.
When terrain is active, exported surface vertices match exact global
world-height samples and slopes determine the soil/rock reference colors.
Decorative stand-in trees are vertically anchored to that surface, and remain
explicitly a nonphysical aggregate ecological visualization.

Voxel solids with heterogeneous material labels now export triangle colors
from their own per-cell materials. Previously an entire compound voxel object
was colored with a single fallback body material, disagreeing with CPU camera
and friction/contact sampling. The exporter has a finite surface sample
budget and refuses unlimited high-resolution terrain.

These GLB meshes are VISUAL assets, not authoritative collision meshes,
nor physically-based vegetation, volumetric light, camera optics or
deformable constitutive solids. No new final strict acceptance gate
is marked complete.
