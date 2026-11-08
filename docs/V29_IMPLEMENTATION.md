# v0.29 — reproducible long-horizon integrated experiment

\`scripts/benchmark_integrated_world.py\` exercises all currently connected
cross-batch owners in ONE physically clocked world: procedural terrain,
CPU rigid mechanics with physical animal actuation and metabolism, finite
rainfall/evaporation, conservative surface/soil water and plant carbon
accounting, world snapshots and independent deterministic restart.

The full runner executes 400 steps by default; the benchmark prints
measured wall-clock speed as a *measurement* rather than inventing a minimum
HPC throughput. Every 20 steps it checks all owner quantities for finite
values and strict closed water/carbon inventories. Two independent copies
of the final state resume with exactly the same physical pose; divergence
is considered a regression. A smaller run is in Pytest.

This is a deliberately small reference scene. It cannot validate
real-fluid turbulence, chemical flame fidelity, articulated life or
infinite multi-agent world scalability. The closed system budgets are
for known water/carbon owners only, not an invalid sum across unrelated
thermochemical reference energies.
