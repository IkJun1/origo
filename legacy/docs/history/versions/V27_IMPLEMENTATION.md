# v0.27 — symmetric impact-work eligibility and resting contact safety

The CPU contact erosion proxy previously used every positive normal impulse
as if it were destructive energy. Resting support creates positive impulses
every time step, so it could cause **nonphysical cumulative wear**.
It also only wore the first registered geometry participant of a pair;
a stone sphere striking a wooden solid in the second contact position could
produce zero wear.

The corrected proxy requires relative impact speed >= 0.5 m/s, evaluates
the single contact's bounded \`impulse**2/(2*m_eff)\` energy proxy, and
apportions its allowance to whichever one or two bodies actually own
editable geometry. It uses the other side's local material as tool hardness,
and never silently invents a voxel geometry for a sphere. The same dynamic
impact condition gates reduced-order acoustic emission. Stationary impacts
are therefore not treated as persistent acoustic sources.

This is still a single contact with an approximate impulse-work relation;
slow abrasive sliding requires tangent displacement and its own constitutive
model. The model does NOT assert calibrated fracture/toughness from these
heuristics. Thermal/chemical owner migration after total voxel removal is
not covered by this change and remains a known integration constraint.
