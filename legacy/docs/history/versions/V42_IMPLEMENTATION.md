# v0.42 — single-shape occlusion for acoustic and optical sensing

`Acoustics.occlusion` and `Acoustics.pressure_at` now optionally receive
the World-owned voxel geometry map. If a rigid body owns an occupied
`VoxelSolid`, the sound visibility ray intersects its real oriented cubes
using the exact same `cast_voxel_rays` geometry as the RGB camera.
The old fallback sphere is used only for nonvoxel bodies. Sound source and
listener bodies do not spuriously block their own rays.

`BodyPort.observe` forwards the same World geometry to audio and RGB.
A long, narrow plant trunk no longer creates an imaginary spherical acoustic
shadow in otherwise empty space. Solid obstacles attenuate according to the
existing .3 scalar attenuation proxy. Regression tests cover a false
bounding-sphere occlusion, a real occupied voxel crossing, rotation, finite-
speed pressure sampling and the raw BodyPort sound waveform.

This is geometrical visibility only, not actual material attenuation
coefficients, scattering, diffraction, waveguide propagation, moving medium
effects or measured sound energy. The independent 3D acoustic wave solver
remains separately modeled and the original strict 48 final gates remain.
