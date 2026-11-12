# v0.38 — individual living plant biomass has a rooted static collider

`CoupledSimulator.bind_plant_collider` maps one identified individual plant
from `PlantPopulation` to a static, collision-enabled World `VoxelSolid`
and `Body` at the actual terrain-ground height. The occupied stem is a
deliberately coarse 1x1xN reference geometry. Its dry physical mass is
`plant.carbon_kg / 0.45` with a clearly declared approximate carbon fraction;
this is the SAME living biomass, not a new independent material reservoir.
The same World voxel is now visible to `BodyPort` and exportable to GLB,
while rigid CPU collisions use its authoritative occupied geometry.

Photosynthesis and grazing update the living mass and, if the quantized
stem dimensions change, regenerate geometry from the original root anchor.
If all carbon is consumed, the associated physical collider is explicitly
retired. Soil carbon/water and plant food-chain accounting remain closed as
in earlier versions. `transactional_step` can replay these synchronized
states without mutating the original simulation.

To prevent a second, nonconservative biomass owner, raw World engrave,
surface wear and fracture of linked plants are explicitly rejected until a
carbon-aware structural damage/debris law is available. Native Chrono
growth rewiring is likewise refused.

This is NOT articulated plant biomechanics, tissue-level growth, true
branches/leaves, nutrient allocation, root mechanics, bark fracture or
calibrated dry biomass. Strong field science validation and all strict
48 acceptance criteria are still incomplete.

Dynamic impacts on a protected plant collider still participate in regular
mechanical collision response, but the generic impulse-to-wear proxy skips
the living body rather than throwing an exception or violating its carbon
ledger. Any ordinary nonliving solid on the opposing side remains eligible
for its own energy-limited wear. Direct World geometry editing is refused.
