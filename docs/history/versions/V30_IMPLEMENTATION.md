# v0.30 — closed individual plant-to-animal-to-atmosphere carbon routing

Existing individual plant carbon and physical animal metabolism now share a
*finite, named dietary carbon ledger*. A bound food source is consumed only
when the named rigid animal is within physical reach of a named living plant.
Transfer is donor-limited; individual plant carbon is debited and animal
dietary carbon is credited, with an explicit energetic reference factor
(3e7 J per kg of carbon). The physical animal's metabolic energy expense
returns the paired dietary carbon to the atmospheric carbon owner.

\`PlantPopulation.total_carbon_kg\` includes the additional named animal
dietary stock, and the existing \`transactional_step\` closed carbon-budget
check now catches creation or deletion across the food chain. The API is
opt-in and normal World animal population aggregates are unchanged. Snapshot
reload checks link identity and roundtrips the new owner maps.

Boundaries: this is a **reduced carbon bookkeeping proxy**, not complete
photosynthetic stoichiometry, gut/organ anatomy, oxygen/CO2 gas transport,
animal body-composition change, calorimetry or calibrated life-cycle biology.
Dietary carbon entering the energy reserve does not yet increase body inertial
mass; strong mass-energy consistency is therefore still a final missing goal.
This partial feature does not close the original 48 acceptance criteria.
