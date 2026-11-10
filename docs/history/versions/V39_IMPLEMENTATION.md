# v0.39 — deterministic regional weather drives real local fields

A new opt-in `RegionalClimateBoundary` queries the existing, deterministic
`Region.weather(day)` climate by the SAME World seed, region and global
clock, without loading or mutating lazy regional aggregate ecology state.

A registered climate boundary supplies daily ambient temperature, solar
insolation and precipitation rate to an actual `CoupledSimulator` step:
the local plant carbon assimilation receives insolation and ambient
temperature, and the finite hydrologic cycle receives `m rain/day / DAY`
rather than an unbounded invented water source. The existing atmosphere
store is still debited for every raindrop, and soil/surface/air water volumes
remain a closed finite budget. Coupling is opt-in and normal flat/legacy
flows retain default ambient and sunlight.

The weather boundary is a reference daily forcing, not Navier-Stokes
atmospheric dynamics, predictive weather or spatially resolved shadowing.
No heat/latent energy is added by rainfall in this coupling; weather
temperature is treated as an EXTERNAL thermal boundary condition. The
regional aggregate ecology remains a separate owner and is NOT silently
merged with individual plant carbon stocks. No final strict acceptance
criteria were changed.
