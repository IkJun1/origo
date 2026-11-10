# v0.24 — copy-on-write transactional CPU simulation steps

The regular coupled step is an in-place multi-domain operator split. Later
failures can occur after earlier owners have mutated. v0.24 adds an explicit
alternative:

    candidate = sim.transactional_step(dt)
    sim = candidate  # explicit commit

The caller's original sim remains **bit-for-bit serializable identically** on
both successful and failed attempts. Candidate steps are evaluated from
\`CoupledSimulator.to_dict()/from_dict()\`, enabling repeatable reconstruction.
All registered coupling state, body geometry, water, soil and plant inventories
are copied, then stage traced. Candidate validates finite owner snapshots and
separate closed water/carbon budgets before returning. On failure,
\`TransactionFailure\` carries the original exception, causal trace and the
pre-step serializable snapshot. No partial candidate becomes authoritative.

**Important boundaries:** This does not clone opaque native Chrono/Newton
internal states. Any native-active World rejects transactional_step explicitly.
Other processes holding references to the OLD World or Body are not implicitly
updated by committing a new candidate. Memory and serialization overhead grow
with the complete coupled state, so large-world HPC deployment should use
copy-on-write state stores or a purpose-built checkpoint engine.
These are research safeguards, not world-scale global atomicity.
