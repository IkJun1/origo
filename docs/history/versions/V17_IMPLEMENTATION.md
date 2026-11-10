# System A v0.17 — native Chrono voxel compound collision shapes (2026-11-08)

## Input PC report

`verification_results_20261108T034534Z.zip` belongs to v0.16 commit `6e11a2cc3d21c8f70bcb638673af7f6fed66a58c`, macOS ARM64, Python 3.13.5. Reported 229/229 pytest cases, 11 basic checks, 50 advanced checks, 15/15 command jobs passed, zero failures. All four optional native probes (Chrono, Newton, Cantera and native World Chrono) were skipped: PyChrono is not installed in the tested Python environment. No verified runtime defect in v0.16 was reported.

## Changes to the actual native physics path

- Added `native_collision.voxel_collision_boxes()`: converts occupied cells into a deterministic *exact* union of nonoverlapping material-homogeneous local-frame cuboids, with per-cuboid material labels and strict maximum of 4096 boxes. Empty cells remain empty; concave voxel unions and cavities do not become a bounding sphere or convex hull. This is a compound collision representation, **not** arbitrary triangle-mesh contact, continuous collision detection or a high-fidelity FEM solid.
- `ChronoCompoundBodies` (legacy alias `ChronoSpheres`) now builds a real native `ChBody` containing one `ChCollisionShapeBox` per cuboid with a local `ChFramed` transform; assigns material-specific `ChContactMaterialNSC` friction values and `Body.mass` / symmetric `Body.inertia_local` through native APIs. The World pose is the COM frame; shape coordinates are relative to it.
- For native ground and sphere bodies, passed explicit `create_collision=True` to easy-body constructors. This fixes a dangerous possibility where visualization geometry may not be a collidable shape in some Chrono versions.
- `NativeMechanicsRuntime` passes `World.geometry` into the actual Chrono backend factory; geometry revisions/added fragments/deleted original rigid bodies trigger full native backend regeneration via `GeometrySync`. Native generation failure does **not** trigger a hidden CPU or spherical fallback.
- Existing native state staging, force/torque transfer, no-double-integration and unsupported-joint / missing-contact-callback gates remain intact.
- Added five compound-related regression tests plus one explicit sphere-collider regression; updated fake Chrono bindings and outdated voxel-rejection expectation. Tests check occupancy/cavities/material labels, native collision frames, per-material friction, native mass/inertia, rebuild after wear, fragmentation, shape budget rejection and unsupported API fail-closed behavior.
- `scripts/smoke_native_voxels.py` probes **real** PyChrono falling voxel contact, changed-geometry rebuilding and split-fragment native registration. `run_validation.py` records it as `native_voxel_chrono` or `skipped` when PyChrono is unavailable.

## Verification

- Local isolated CPU: **235/235 pytest passed** (prior 229 plus six new tests), **50/50 advanced numeric checks**, and default runner **15/15 executed jobs passed**. Optional native jobs: **five skipped**, including new `native_voxel_chrono`.
- The mock-based Chrono unit tests prove interface/shape registration *contract*, **not** that the native binding version on a workstation works or that simulated contact is physically accurate. No actual PyChrono installation available in this environment.
- Standard PC command: `uv run python scripts/run_validation.py`. Review both `native_world_chrono` and `native_voxel_chrono` in `summary.json` of the ZIP. If skipped, native integration remains unverified; if fail, upload its log.

## Remaining engineering gates

1. Verify on an installed PyChrono version that `ChBody`, `ChCollisionShapeBox`, `ChFramed`, inertia setting, material friction, and collision-enabled easy constructors work. Adapt version-specific binding differences **based on actual PC diagnostics**, not unverified guesses.
2. Compound box collision may need many shapes on complex/high-resolution voxel surfaces; shape budget deliberately blocks excessive cases. Add surface simplification or watertight mesh collision with explicit accuracy/error budgets for scale.
3. Native per-contact events, multi-point force/impulse feedback to `CoupledSimulator`, distance joints, continuous collision, solver/body properties and actual fracture FEM coupling are **not yet implemented**. Coupled native stepping still fails closed because contact callbacks are unavailable.
4. General long-running physics, human body biomechanics, world-scale ecology and original strict 48 completion criteria remain open.

Sources: official Chrono [Rigid Bodies](https://api.projectchrono.org/rigid_bodies.html) and [Collisions](https://api.projectchrono.org/collisions.html) API descriptions. Confirm Python bindings separately on the actual installed Chrono wheel/conda package.
