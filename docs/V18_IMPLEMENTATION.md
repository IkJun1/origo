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
