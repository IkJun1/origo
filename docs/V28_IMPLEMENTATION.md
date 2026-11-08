# v0.28 — owner-safe final voxel erosion

\`VoxelSolid.removed_volume_ball\` now accepts a precommit \`on_empty\`
callback, invoked **only** if the selected wear operation would remove
every remaining occupied cell, and BEFORE the occupancy, effective
mass, geometry revision or material provenance is mutated.

World wires this callback to the existing topology guards, so a geometry
whose ID still owns thermal/chemical/field state refuses complete
erosion rather than deleting its rigid body and stranding the attached
state. Shapes without external owners can still retire normally, leaving
their detached matter in the material-specific debris ledger.

The guard adds no duplicate voxel preview and does not prohibit normal
partial erosion or explicit safe topology splitting.
Fully coupled multi-owner retirement and associated total enthalpy migration
are still open; this change prevents a corrupt untracked state, rather
than silently pretending to handle all conservation bookkeeping.
