# v0.44 — tool-work-limited finite terrain excavation and returned soil

This new **explicit simulator API**, not an agent-native magical action,
\`CoupledSimulator.excavate_soil(at_xy,radius_m,work_j,tool_material)\`,
converts mechanical work through the soil material's approximate
specific-wear proxy into an upper bound on excavated bulk sediment volume.
Only finite *already existing* loose-bed stock may be removed. Material
is debited from the World.terrain sediment owner and credited to the
existing detached \`World.debris['soil']\` inventory at the SAME dry bulk mass.

The reverse \`place_soil_debris((i,j),mass_kg)\` transfers precisely the
available stationary soil debris back into either a local mobile bed
(raising true physical/visual terrain) or a wet, suspended sediment cell.
Detached soil with nonzero known linear momentum is REJECTED rather than
silently losing mechanical momentum. Dynamic terrain roots, RGB/GLB,
ground contacts, water bed and finite material owners are re-synchronized.

The sum of finite mobile sediment plus the named soil debris source is an
inspectable conserved mass ledger. Excavation and explicit debris placement
are administrative physical-material APIs that require an external tool
kinematics/energy bookkeeping contract; no agent can gain soil simply
by requesting a semantic 'dig' action from B/C. Tool work is not yet
withdrawn from an actuator's chemical/electric/kinetic energy reservoir.
Soil strength, loose/granular geomechanics and contact force calibration
remain reduced-order, not demonstrated physical accuracy. The original
strict 48 criteria remain open.


**v0.48 update:** The loose-soil excavation API now uses 2 × nominal
soil yield stress (J/m³) rather than the unrelated abrasive-wear
coefficient. See V48 for impact-driven work bounds and limitations.
