# v0.49 — atomic multi-step simulation with correct soil owner mass

\`CoupledSimulator.transactional_advance(seconds,dt,...)\` clones an entire
authoritative World and its explicit coupled owners ONCE and advances all
requested steps in that isolated candidate. Every candidate step checks
finite and bounded stage metrics plus all explicitly closed water,
carbon and soil inventories. The caller must ADOPT the returned simulator.
Failures raise \`TransactionFailure\` with stage trace, cause and the exact
original snapshot, without modifying source state. This is cheaper than
serializing and restoring at EVERY step in repeated transactional_step
calls. Native Chrono remains a solver reconstruction, not a copy of
internal contact-cache/warm-start state.

The soil conservation owner is correctly expanded from just the
mobile sediment cells to the **full physically fungible soil inventory**:
loose bed and suspension + soil-mass cells in other editable solids +
named detached soil debris. Genuine ground impact excavation or World
voxel wear can therefore move material across owners without triggering
a false conserved-mass failure. The original v0.43 snapshot and default
separate sediment owner tests retain the same budget label and values.

The improved transaction proves internal consistency, **not** global
thermodynamic accuracy, realistic friction/damage, limitless world size
or arbitrary native contact/FSI rollback. Scene modifications outside
the owned budget contracts, non-reproducible external callbacks and
runtime histories are not implicitly rolled back by in-place operations.
The 48 strict acceptance criteria remain open.
