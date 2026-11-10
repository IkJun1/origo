# v0.26 — force-driven 3D animal proxy and metabolic state

Optional living animal entities can now register a *real World rigid body*
with species-dependent sphere proxy mass/radius. A rule-based target seeking
controller applies horizontal forces only when the body is near ground and
has a viable energy reserve. Its pose is updated **from the mechanics
integrator**, never directly teleported. Reduced basal+traction metabolism,
work expenditure, body temperature, fatigue, contact stress and coarse tissue
injury are tracked. Per-animal state is serialized within CoupledSimulator and
validated against World animal/body identities on reload.

The high-level Utility AI remains rule-based and separate from System B/C;
this motor is an additional opt-in physical execution path, not trained
animal intelligence. It has NO articulated skeleton, tendon actuation,
ground traction impulse equal-and-opposite to soil, genuine gait, validated
species physiology, external dietary intake or conservation of biomechanical
metabolic heat. Native Chrono animal gait is explicitly not yet enabled.
The current contribution is a causal force-based proxy with re-playable
metabolic bookkeeping, not a complete organism.

Smoke and unit tests cover motion, grounded actuation, energy exhaustion,
impact tissue effect, persistence, CPU-only contract and transactional replay.
Final 48 strict completion criteria are unchanged.
