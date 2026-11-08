# v0.50 — finite thermal body heat pays for local snow fusion

An explicitly registered nearby ThermalNode may transfer its owned sensible
energy into a real finite snow-water equivalent cell. The body-to-snow
transferred heat is limited by the local physical conductance, the source
body's stored heat above 273.15 K and the available snow's latent fusion
heat (334000 J/kg). The donor loses the same Joules credited to melting.
Exact water-equivalent volume is transferred to SurfaceWater, preserving
the finite atmosphere/surface/soil/snow water inventory.

Each coupling stage stages all snow, liquid and body-temperature values to
avoid double spending material or heat when several linked bodies participate.
It rejects heat sources outside spatial reach. World terrain, ground contacts,
RGB/GLB and plant roots all receive the changed snow surface. The heat journal
and body/cell links round-trip through World snapshots and candidate stepping.
Old snow snapshots without the additional heat journal remain supported.

Limitations: the existing degree-day climate melting pathway is externally
forced, not thermodynamic energy-closed; set melt_rate_m_s_k=0 for local
paired-energy studies. Ambient convection/radiation of linked ThermalNodes
is another external energy boundary. Snow temperature below melting,
ice heat capacity, crystallization, vaporization, phase-front conduction,
and weather coupling are NOT fully simulated. The original 48 strict
acceptance gates remain unmet.
