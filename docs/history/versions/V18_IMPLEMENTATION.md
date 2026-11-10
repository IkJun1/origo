# System A v0.18 — Chrono contact observations, compliant joints and opt-in multiphysics stepping

## Precondition and evidence

User's Apple Silicon native test ZIP `verification_results_20261108T041114Z.zip`
was executed against v0.17 commit `93bb78e94de6b45fc64ed1843d1141a710887998`.
All **235/235 pytest**, 50 advanced numerical checks and **20/20 runner jobs**
passed, including actual PyChrono spheres, World, voxel compounds, Newton
and Cantera. No skipped native tasks. `pychrono` import works even though
`importlib.metadata.version('pychrono')` is `null` under the conda distribution;
this is metadata only, **not an experiment failure**. The current work does not
attempt to modify that package metadata.

## Real implementation and ownership

1. `native_contacts.NativeContactObservation` captures a contactable pair,
   contact points A/B, contact-frame X-axis normal (A→B), Chrono-reported
   local reaction-force and torque components, signed separation and the
   solver substep identity. Values are immutable, finite, unit-checked and
   **never exposed as `mechanics.Contact.impulse`**.
2. `ChronoCompoundBodies` uses the installed `ReportContactCallback` and
   `GetContactContainer().ReportAllContacts` API when available. Both 9- and
   10-argument callbacks are accepted (constraint-offset ABI variation).
   Contactable→World ID resolution is explicit; the fixed floor maps to
   `None`. Unknown contacts, invalid normals, excessive contacts and silent
   callbacks fail before any native pose update reaches World.
3. Observations are collected after each native solver substep. `World`
   exposes `native_contact_observations()` as an **ephemeral** interface;
   geometry/physics snapshots intentionally do not serialize them. Backend
   rebuilds and failed native integration invalidate stale observations.
4. `CoupledSimulator.step(..., native_contact_mode='observe_only')` and
   `CoupledSimulator.advance(..., native_contact_mode='observe_only')`
   opt into the same fluid/heat/chemistry operator splitting with **Chrono as
   the only mechanics integrator**. A missing contact observer refuses the
   step *before field mutation*. Native contact counts are diagnostic;
   impulse-triggered wear and acoustic sources remain DISABLED. The default
   `native_contact_mode='reject'` retains the v0.17 safety gate.
5. `World.DistanceJoint` becomes a Chrono `ChLinkTSDA` with rest length,
   spring stiffness and damping, anchored at the initial centers. It remains
   a **compliant spring/damper, not a rigid length constraint**. Joint
   creation/modification/removal forces native rebuild via the World state
   fingerprint, and removing a body still deletes dangling World joints.
6. CPU reference mechanics and existing native sphere/voxel APIs remain
   unchanged by default.

## Verification gates

- CPU/fake binding unit tests assert exact per-substep contacts, geometry,
  10-arg callback compatibility, strict ID/normal validation, no synthetic
  impact impulse, no sound/wear in observe mode, complete native failure
  rollback, transient snapshot behavior, joint coefficient registration and
  joint reconfiguration rebuild.
- **New native smoke:** `scripts/smoke_native_contacts.py` expects actual
  contact observations from a falling sphere, then executes coupled
  observe-only stepping without sound/wear.
- **New native smoke:** `scripts/smoke_native_joints.py` expects a compliant
  joint to contract and verifies dynamic stiffness change and removal.
- The optional smoke scripts run under the `native_contact_chrono` and
  `native_joint_chrono` entries of `scripts/run_validation.py` whenever
  PyChrono is installed; otherwise they are clearly skipped.

## Limitations and exact missing work

- Actual PyChrono callback and TSDA APIs **cannot be exercised in this isolated
  CPU environment**. The new native smoke must pass on the installed Mac;
  fake API tests are not proof of native compatibility.
- Chrono NSC reported contact reaction values are not automatically equivalent
  to the reference CPU one-shot contact impulses. No calibrated impulse,
  acoustic emission, erosion, fracture energy, or contact-driven FSI is
  asserted. Additional calibration, orientation checks and timestep-convergence
  experiments must precede such side effects.
- The native observation mode does not supply a strong implicit multiphysics
  integrator, solve soft-body deformation, model real shear wear, guarantee
  field/World rollback after a later solver failure, or implement CCD,
  arbitrary mesh collision or rigid mechanical constraints.
- The user's original 48 strict final completion criteria remain unchanged.

## Local verification after implementation

- Isolated CPU environment: **249/249 pytest**, basic numerical 11/11, advanced numerical 50/50; full validation **15/15 executed**; 7 optional native tasks skipped (including two newly added). ZIP generated with no runner failure.
- The native code path is ready for Mac verification with the same one-command runner; real PyChrono callback and TSDA behavior is **not yet experimentally confirmed** for v0.18.


## Apple Silicon native regression — 2026-11-08 (follow-up)

User's full-profile validation archive `verification_results_20261108T043301Z.zip`
was collected on macOS ARM64 with commit `a70f173ae7cdbbf1f4efcd5359c66654ebc2f0d3`.
It reports **249/249 pytest passing**, **19/22 runner jobs passing**, and
three crashed native jobs (`native_chrono`, `native_voxel_chrono`,
`native_contact_chrono`; exit code -6). All three terminate from a
`Swig::DirectorMethodException` in
`ReportContactCallback.OnReportContact`. Native joints and World-only
stepping pass. The archived log does not disclose the underlying Python
exception, so a specific contact decoding/mapping failure cannot yet be
established conclusively.

Corrective change: the callback now captures any Python exception and
returns `False` to SWIG, allowing Python to raise the original exception
after `ReportAllContacts` returns. Also try the modern `CastToChBody`
contactable downcast before the legacy `CastContactableToChBody`, with a
named-body fallback for supported proxies. Added fake-binding regression
tests for the protected exception boundary and the newer cast name.

**Real PyChrono rerun required.** These changes prevent an ordinary
collector exception from crossing SWIG and improve API compatibility;
the Mac smoke jobs must run again to establish whether contact decoding
now succeeds. Do not mark native contact support verified from unit
tests alone. No change to the original 48 final acceptance criteria.

## Automated native Linux verification — 2026-11-08

A dedicated GitHub Actions workflow at `.github/workflows/native-chrono.yml`
checks out `main`, creates a fresh Linux x86_64 micromamba environment with
Python 3.12 and **actual PyChrono 10.0**, installs this project and runs
`python scripts/run_validation.py --profile full` without `--skip-native`.

- Workflow: `system-a-native-chrono`, run
  [42448329970](https://github.com/IkJun1/world-simulator/actions/runs/42448329970)
  at commit `1e1ec48d99a4d1443f59fafa7b0d33f2fc84edd5`.
- Full runner output: **20 passed, 0 failed, 2 skipped**.
  Only `native_newton` and `native_cantera` were skipped (not installed).
- Actual PyChrono `native_chrono`, `native_world_chrono`,
  `native_voxel_chrono`, `native_contact_chrono`,
  `native_joint_chrono` all **PASSED**.
- The formerly crashing callback jobs
  `native_chrono`, `native_voxel_chrono`, `native_contact_chrono`
  have been exercised on installed PyChrono 10.0 **on Linux**.
- The workflow saves the complete validation ZIP as an Actions artifact even
  when a later validation case fails; artifact retention is 14 days.
- The Linux outcome does **not** prove that macOS ARM64 SWIG bindings behave
  identically; the user's previous macOS abort needs a separate same-commit
  rerun before its OS-specific status can be declared resolved.
- Small smoke tests validate the registered native adapter operations, not
  long-duration collision stability, physical fidelity or all 48 final criteria.

## Full native engine CI — 2026-11-08

The same Linux native workflow now installs all three optional packages
(PyChrono 10.0, Newton 1.7.0 with Warp 1.17.0, Cantera 3.2.0)
in a Python 3.12 micromamba environment on GitHub Actions.
At commit `fe0b64d77ac112595b52c8b3569453e7758ae591`,
[run 42448497622](https://github.com/IkJun1/world-simulator/actions/runs/42448497622)
reports **22/22 runner jobs passed, zero failures and zero skips**.
Specifically all seven native tasks passed:
`native_chrono`, `native_newton`, `native_cantera`,
`native_world_chrono`, `native_voxel_chrono`,
`native_contact_chrono`, `native_joint_chrono`.
A new validation ZIP is saved as the `native-linux-validation` Actions artifact.
This is actual Linux-native library execution, not mocked unit tests, but
macOS ARM64 and GPU-based solver runs have not been established by this run.
