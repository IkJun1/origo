# v0.25 — finite atmosphere, rainfall, infiltration, transpiration, evaporation

\`HydrologicCycle\` distributes finite atmospheric water into the same
world-coordinate SurfaceWater basin, then returns a donor-limited amount
from the surface to atmosphere. \`SoilWaterGrid\` still owns infiltration and
plant roots return transpired water to atmospheric storage. The coupled step
now supports a closed volume budget across all three owners, including
precipitation and evaporation.

Climate rates are explicitly prescribed reference forcings, not full
atmospheric simulation. Rainfall is uniform per local basin and evaporation
does not yet debit a calibrated latent heat account. Such forcing cannot
be used to claim realistic precipitation or thermo-hydrology. The
\`transactional_step\` closed water-budget check includes these transfers
without double counting. The model remains strictly opt-in and backward
snapshot-compatible under its optional schema-11 fields.

The original final 48 requirements, notably multi-scale groundwater,
moving free surfaces, meteorology and thermal latent heat, remain open.
