# System A v0.66 — full world-frame rigid Euler gyroscopic dynamics

The CPU reference integrator previously changed angular velocity only from
external torque: omega_dot = I_world^-1 tau. This formula is only correct
for isotropic inertias or special spin axes. As a non-spherical voxel body
rotated, its world inertia tensor changed while omega remained constant,
generating total angular momentum without any external torque.

The integrator now solves I_world omega_dot = tau - omega x
(I_world omega) for true rotated anisotropic local 3x3 voxel tensors.
This includes correct torque-free precession for asymmetric rigid
solids. Isotropic sphere bodies retain their old fast path.
Small-step numerical audits check total world angular momentum, kinetic
energy, pure spin and exact restart. This remains a first-order explicit
reference integrator requiring suitably small time steps; high-speed
off-axis spin, large impacts and constraint stabilization need stronger
implicit/symplectic integration.
