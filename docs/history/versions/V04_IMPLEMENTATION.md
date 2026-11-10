# System A v0.4 — workstation verification follow-up

Baseline: `bd37a70b8b2d1c710bd62a5daebc81229bb5a668`.
Evidence: user-supplied `verification_results_v0.3_bd37a70.zip`, Apple M4 workstation.

## Applied and checked

1. Integrated the workstation's `fixes.patch`: reject boolean protocol values and oversized integers; include pipe writes in the agent response deadline; add a non-reading child regression test. The patch applied without conflicts.
2. Added an explicit per-agent request lock, no-progress pipe-write error handling, child reaping after timeouts, and repeated large-observation tests. This is still an API boundary, not an OS security sandbox.
3. Replaced per-step Python `lil_matrix` construction and sparse direct solve in `IncompressibleMAC3D.project` with a cached sparse Kronecker Neumann operator and preconditioned conjugate gradients. Removes the constant-pressure nullspace by zero-centering the right-hand side. The solver checks convergence; it does not silently accept nonconvergence. MAC boundary conditions and finite-volume pressure correction are unchanged.
4. Added cached-operator and repeated pipe exchange regression tests.

## Local verification (CPU environment)

- `PYTHONPATH=src pytest -q`: 87 passed.
- `scripts/validate_numeric.py`, `scripts/validate_advanced_numeric.py`, and 10 scenario probes: executed without error.
- 32^3 pressure projection microbenchmark: first projection approximately 0.16 s, cached subsequent projection approximately 0.11 s on the available container CPU, with post-projection max divergence around 1e-11 s^-1. This is not a full CFD step benchmark and is **not** directly comparable to the Apple M4 2.13 s full-step measurement.
- No Chrono/Newton/Cantera/preCICE native execution in this container. The workstation v0.3 native results remain evidence only for that exact prior commit/environment.

## Remaining gaps

- Newton CUDA device, VRAM, dynamic topology; high-fidelity deformable solids and fracture; native FSI and real-solver preCICE coupling; agent OS isolation; real-world material calibration.
- Sparse CG projection is still a local incompressible box approximation. For very large 3D domains, multigrid/AMG, moving solid boundaries and free surfaces require separate development and validation.
