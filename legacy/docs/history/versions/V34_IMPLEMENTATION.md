# v0.34 — World audio events to finite 3D wavefield injection

The separate 3D linear-acoustic solver now has an opt-in bridge from
\`World.emit\` through \`CoupledSimulator.link_world_audio_to_wavefield\`.
A 3D metric origin maps world XYZ source locations to the field's finite
grid cells, with an explicit input gain and a persisted per-field event
cursor. Events predating link creation are not replayed. New finite in-domain
events deposit one pressure pulse and their actual incremental wavefield
energy is recorded in a distinct source-energy journal. An out-of-domain
event advances the cursor but does not deposit energy. A source-history
prune invalidating a cursor fails closed rather than duplicating events.

The bridge handles an event as *one impulse*, **not** its full waveform.
The historical \`Sound.amplitude_pa_m\` is a reference pressure-distance
quantity, NOT automatically a physical pressure-cell source amplitude;
\`gain_pa_per_pa_m\` is an explicitly calibrated-by-caller proxy. This
feature does not perform radiation impedance, monopole source volume
velocity, pressure waveform synthesis, atmospheric loss or moving
object acoustics. Real source spectra and face/material reflections
still need a dedicated validated coupling law. The 48 strict gates
remain open.
