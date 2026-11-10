# v0.32 — source-free 3D periodic Maxwell wave solver

A new standalone \`PeriodicMaxwell3D\` integrates the **actual vacuum**
curl equations with explicit physical lightspeed, co-located periodic
central differences and symmetric half-B/whole-E/half-B stepping.
This is NOT a standard Yee staggered lattice; it is a reference
energy-stable central curl discretization with known numerical dispersion.
It checks three-dimensional finite fields, periodic discrete electric
and magnetic divergence, finite electromagnetic energy, CFL safety and
stage snapshots. The coupled coordinator owns optional Maxwell subfields
and advances them through the same world clock when the selected dt can
resolve the physical light speed.

Crucial multirate limitation: ordinary 0.01-s world steps cannot resolve
a 1-m Maxwell mesh with c=299792458 m/s. Such requests are refused *before*
mutating the other physics owners, not silently accelerated by lowering
lightspeed. Actual production-scale multirate/implicit EM, dielectric and
conductive materials, free charges/current sources, absorbing boundaries,
optical-frequency separation and thermal/Joule coupling are NOT implemented.
This is a real, limited vacuum wave research module, not a completed
electromagnetic domain or the final 48-criterion acceptance.
