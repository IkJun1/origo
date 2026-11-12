# v0.87 — World snapshot isolation and CFL event rollback

The World and Region snapshot encode/decode boundaries now copy nested
mutable journals, debris and region event lists. A rejected adaptive CFL
candidate cannot append phantom events to the authoritative World through
a shared Python list reference.

Regression: tests/test_world_snapshot_isolation.py checks original/snapshot/
candidate isolation in both directions, including independent candidate
branches. tests/test_adaptive_advective_flux_pipeline.py verifies the
committed face-event count against actual accepted substep reports and
compares the freshly reopened on-disk World with the CPU reference.

Scope: W03/W04/I01 partial correctness repair; no claim of final SA-1.0
acceptance, large-scale multirate LOD or native-engine checkpointing.
