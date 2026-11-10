# System A v0.9 — Moving voxel-face chemical exchange, sensible heat advection, and buoyancy

**2026-11-08 · CPU reference implementation · intentionally reduced-order**

## Why this work followed v0.8

The workstation ZIP `verification_results_20261108T013457Z.zip` was produced from v0.8 SHA `3b92093bc19055d23835b6ffc2d6f216caa5f0a2` on macOS ARM64 / Python 3.13.5. It recorded **138/138 pytest**, **11/11 basic numerical**, **20/20 advanced numerical**, and **8/8 executed validation commands** passing. Chrono/Newton/Cantera were skipped because absent. No regression failure was identified, so work proceeded to the next planned physics integration.

## Code that now executes

1. **Exposed voxel surface exchange** (`src/systema/surface_coupling.py`). An exposed face is a voxel side bordering an unoccupied voxel or the outside of the voxel volume. For each step, face-centre coordinates are transformed by the object's current orientation and centre-of-mass position into the world frame, then mapped into cells of a *finite* MAC grid with a specified world-space origin. Area is summed by destination cell in m². Surfaces change after physical movement, rotation or voxel modification. Face-midpoint assignment does **not** compute sub-face clipping, occlusion by neighboring objects, or actual boundary-layer diffusion. Internal sealed cavities also count as exposed voxel faces in this approximation.
2. **Surface-limited O₂** (`CoupledSimulator.link_surface_exchange`). A user-supplied flux coefficient [mol/(m²·s)] limits extraction from each participating gas cell to `area × flux × dt` and to the inventory actually available. O₂ unused by the chemical reaction is returned in proportion to the amounts drawn from the contributing cells. This is a phenomenological supply cap, not Fick/Arrhenius wall kinetics.
3. **Surface-mapped chemical exhaust**. Selected gas species leave the `ReactiveObject` inventory and are deposited across participating cells in proportion to exposed face area; the owner is debited by the same amount. Optional `release_rate_per_s` uses `-expm1(-rate*dt)` per step, which makes release of a fixed pool invariant to time-step subdivision. `None` transfers the complete available species pool immediately. Matter is retained in the object if there are no mapped faces.
4. **Surface-mapped reaction heat**. A configured fraction of the reaction's released energy is deposited across aligned `HeatField3D` cells using surface-area weights, with the remainder delivered to the object's thermal node. This is a local sensible-heat *source* only. It does not account for reactant/product formation enthalpies in moving gas parcels.
5. **Conservative heat advection in a uniform-capacity local gas** (`HeatField3D.advect_sensible_heat`, `CoupledSimulator.link_gas_heat_advection`). The same MAC donor-cell fluxes used for transported gas now also carry volumetric sensible energy. It requires the heat grid to match the MAC grid in pitch/shape, uniform `density*cp`, and a discretely divergence-free velocity field. Energy is conserved inside the closed box up to floating-point tolerance. Nonuniform thermal capacity is explicitly rejected rather than silently transported incorrectly.
6. **Boussinesq buoyancy feedback** (`IncompressibleMAC3D.apply_boussinesq_buoyancy`, `CoupledSimulator.link_thermal_buoyancy`). Local temperature differences add `g * beta * (T_face - T_reference)` to vertical MAC velocity faces; the pressure projection restores incompressibility. Flow can then move sensible heat in the next step. This is only a small-density-variation, closed-box model; it does not solve compressible momentum, mass expansion, species-dependent density, or total energy.
7. **Persistence/diagnostics**. `CoupledSimulator` snapshot v5 persists new surface, heat advection, and thermal buoyancy links and new diagnostics; v1–v4 snapshots remain loadable. Existing fixed-cell exchange calls remain available and are mutually exclusive *per reactive body* with the new surface-link mode. A body whose structure is exhausted drops its live surface link.
8. **Reproducible example and verification**. `uv run python -m systema surface-demo` shows surface remapping after a controlled move, O₂-to-products exchange, heat advection, and buoyancy feedback. The full one-command validator runs this demo and records `logs/surface_demo.log` in the result ZIP.

## Concrete checks and results

Local reference environment (preinstalled CPU dependencies; `PYTHONPATH=src uv run --no-project` was used only because this runner has no access to its online package index):

- **150/150 pytest tests passed**, including 12 new surface/thermal tests; 0 skipped.
- **27/27 advanced numeric checks passed** (20 existing + 7 new, including exposed area, oxygen bound, mass/elements, reaction heat source energy, passive heat advection and post-buoyancy projection).
- Existing 11 basic numeric checks and scenario suite passed.
- Full diagnostics runner with optional native checks disabled: **9/9 executed tasks passed** and ZIP generated under `verification_results/`. The standalone surface demo reported reactive mass error `-8.88e-16 kg`, maximum tracked element error `5.68e-14 mol` and MAC divergence `3.58e-15 s^-1`. These are conservation checks in a toy domain, not estimates of real-world accuracy.
- Mac v0.9 revalidation and actual Chrono/Newton/Cantera execution **not yet performed**.

## Explicitly NOT implemented or scientifically validated

- Surface-face intersection area, shadows/occlusion, spatial reaction-front propagation, soot/ash transport, turbulent mixing, high-resolution moving solid-fluid boundary conditions, open-box inflow and outflow, full FSI, or global scale chemistry.
- Gas composition and temperature do not yet update thermodynamic density, equation of state, pressure work or species heat capacities; the buoyancy feedback is an *incompressible* Boussinesq proxy.
- Physical heat capacity and formation enthalpy of the emitted/consumed chemical moles, kinetic/viscous energy exchange and latent heats are not fully reconciled in one energy ledger. Do not infer global energy conservation from the scoped heat advection/source checks.
- The full 12-domain/48-item System A completion checklist is **not** satisfied. This version advances partial criteria in chemical exchange, heat-fluid coupling, solid-fluid spatial registration and snapshot continuity.

## Next engineering work

Introduce geometrically resolved boundary flux with sub-face clipping and accessibility, species-specific gas enthalpy/heat capacities and auditable global energy ownership, then increasingly realistic fluid density/buoyancy and dynamic boundary interactions. Work toward stress-derived fracture and true material continuum coupling remains independent and high priority.
