# v0.33 — explicit finite-volume 3D acoustic wave solver

System A now has an optional *actual 3D* linear acoustic field:
cell-centered pressure and face-centered air velocity, reflective no-through-
flow outer boundaries, and a time-symmetric explicit integration of
\`dp/dt=-K div(u)\`, \`du/dt=-(1/rho) grad(p)\`.
The pressure/kinetic energy inventory is inspectable in Joules. A
finite localized source changes the energy explicitly; closed-domain
propagation checks wave spread, bounded energy drift, unchanged wall-normal
velocities, snapshots, restart and a sound-speed CFL condition.

Optional fields advance on the same CoupledSimulator clock and reject too-
large time steps before mutating other owners. This is linear acoustics in a
homogeneous motionless medium, not non-linear aeroacoustics, material-specific
reflection, anatomical voice, speech learning, diffractions in arbitrary 3D
obstacles, or a coupled moving-mesh fluid/solid wave simulation. The existing
reduced-order source/receiver acoustics service is still separate from
the wavefield; physical sound emitters are not automatically mapped to
finite-volume source cells. Thus the final 48 criteria remain unmet.
