# v0.41 — integrated persistent living-world stress test

`scripts/benchmark_living_world.py` runs the SAME reference world with
World terrain, physical plant collision geometry, RGB sensing,
force-controlled individual animal, finite plant/atmospheric dietary
carbon, real regional daily climate, surface-water transport, soil
infiltration and lateral saturation transport, finite atmospheric
rainfall/evaporation and individual-plant root uptake. All domains share
one clock; a single test verifies their cross-module contracts.

The benchmark samples a closed water volume, a closed carbon inventory,
and the plant collision mass derived from the SAME plant carbon owner.
It records observed wall-clock cost per step, and reconstructs TWO
independent checkpoints to verify deterministic replay. It renders actual
camera rays through the living world's voxel geometry and terrain.

This is regression coverage, not an experimentally calibrated ecosystem,
an unlimited-world performance assessment, or evidence of 48 strict
completion criteria. Conservative book-keeping does not mean the
reduced-order vegetation and animal kinetics are physically accurate.
