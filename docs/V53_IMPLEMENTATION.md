# System A v0.53 — executable closed-budget living-world prototype

## Run on CPU (Python >= 3.11)

    uv run python -m systema living-demo --out output/living_prototype --steps 30
    uv run python -m systema living-demo --out output/living_prototype --steps 30 --export-glb

This creates before/after raw RGB camera PNGs, a complete coupled-system
JSON checkpoint and a report containing per-owner physical units,
closed water/carbon inventory residuals, individual plant/animal state,
and deterministic resumption test. Optional GLB uses the same terrain
and occupied voxel geometry as the camera.

The same World has procedurally continuous terrain, 3D rigid/voxel contact,
finite water/soil/atmospheric transfers, regional weather, sunlight shadows,
individual plants with mass-owned collision voxels, a rule-controlled
force-driven animal with finite food carbon and an editable wooden log.
There is **no System C human cognition**. The reference observer is
privileged, and cannot be used as sensory input for a learning agent;
System C must use the separate BodyPort data contract.

The multi-step candidate copies the entire world before executing and
verifies separate water and carbon closed budgets on every substep. The
original World is unchanged. This is a runnable research prototype, NOT
a realistic model of full ecosystem metabolism, mechanical fracture,
fluid-structure interactions or developmental intelligence. It cannot
replace the original 48 strict final acceptance gates.
