# v0.48 — observed ground impact can modify finite terrain material

Opt-in \`enable_terrain_impact_excavation\` ties actual CPU rigid
sphere/voxel ground contact impulses and relative speeds to the finite
soil removal pathway. The observed impact supplies an energy UPPER BOUND
from pre-impact translational kinetic energy and impulse²/(2m), then
applies a tunable fraction to physical soil displacement. Resting
support contact, untracked/zero-speed impacts, unsupported native
impulses, snow-covered surface and hard exposed bedrock are excluded.

Previously quasi-static digging reused the calibrated-in-future,
high-resistance \`soil.specific_wear\` contact-ABRASION coefficient,
implying approximately 1e9 J/m³ for loose soil. The explicit loose-soil
quasi-static shear proxy now uses 2 × the soil catalog's nominal yield
stress in Pa (dimensionally J/m³), with tool-hardness effectiveness and
finite buried stock. The coefficient remains illustrative, not a field-
measured excavation strength; kinetic erosion uses a work budget that
cannot exceed bounded preimpact kinetic energy. Removed earth still
passes into the World material-specific soil debris ledger, without
destroying its known momentum. This does not remove bedrock or replace
a sophisticated dynamic Drucker–Prager/Mohr–Coulomb granular model.

This makes one causal tool/material manipulation possible through
actual contacts, rather than only a semantic command. It does not yet
measure continuous blade stroke work, bucket geometry, fracture
mechanics, actual tool holding/hand joints, actuator energy ownership or
soil-grain FSI. Existing 48 strict acceptance criteria are unchanged.
