# v0.31 — safe copy-on-write candidate with real PyChrono

\`CoupledSimulator.transactional_step\` can now operate on default authoritative
PyChrono world states, with explicit
\`native_contact_mode='observe_only'\`. It serializes the source World and
all coupled owners, reconstructs a NEW actual ChSystemNSC (including bounded
terrain collision patch, joints and voxels), and runs a separate coupled
native step. No native call is made on the original PyChrono instance.
Successful candidates are explicitly adopted by the caller; failures return
\`TransactionFailure\` and a trace without mutating the original.

Safety rules: custom factories/backends are rejected (no general clone
contract). Native impact impulses, wear and sound remain uncalibrated and
disabled. Rebuilding from World authoritative state does NOT clone
Chrono solver internals, persistent contact caches or warm starts, so
the new trajectory is not asserted to be bitwise identical to a
continuously advanced native solver. Full-world copying is expensive.
The new actual-PyChrono smoke case checks two generations of native
candidate steps and original-state preservation. This is transactional
copy-on-write at application level, not an implicit strong FSI solver.
