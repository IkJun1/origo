# System A v0.21 — isolated thermal owner repartition during solid fracture

## Supported ownership transition

- `CoupledSimulator.fracture_thermal` and
  `CoupledSimulator.split_disconnected_thermal` explicitly mediate
  destructive `World` topology changes of isolated thermal bodies.
- Children inherit the parent rigid motion from `World._spawn_components`,
  including angular-velocity-induced linear velocities, and its mixture
  inventory is mass-partitioned by existing World ownership logic.
- `ThermalNode` owner is removed only after child nodes have been staged and
  energy-equivalence checked. Child masses are authoritative actual fragment
  masses; common equivalent specific heat capacity/temperature conserves
  thermal node energy, and thermal exchange surface area is allocated by mass.
- The old raw `World.fracture` / `World.split_disconnected` guard remains
  closed for coupled thermal objects; only the coordinator may authorize the
  single transition.

## Safety gates

- Chemical/reactive parcel owners, links to heat/oxygen/gas fields, linked
  thermal conductance edges, circuit heat mapping, phase water and other
  unknown coupled owners still REFUSE to split. Their partition laws are
  not implemented and must not be silently duplicated/dropped.
- Thermal and geometry mass disagreement refuses migration.
- These explicit helpers are not a global atomic rollback engine: later
  unexpected native/runtime failure remains a separate issue.
- Heterogeneous material temperature-dependent heat capacity is not
  composition-resolved: the partition uses the parent's equivalent cp.
- A plane cut is the existing voxel proxy, not real fracture FEM.

## Evidence

Added unit tests and a full-validation smoke job for thermal energy, world
mixture inventory, linear momentum, id migration, save/restart, no-op
fracture and fail-closed ownership guards. Native/CI verification is required
before accepting the functionality. Original 48 strict completion gates remain.
