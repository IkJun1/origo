"""Acoustic and Maxwell wave fields, circuits, fluid and electric body forces (A, E, F)."""
from __future__ import annotations
import math
import numpy as np
from systema.k_mechanics.voxel_contacts import voxel_displaced_volume
from systema.e_electromagnetism.maxwell import PeriodicMaxwell3D
from systema.a_acoustics.acoustic_wave import AcousticWaveField3D
from systema.a_acoustics.acoustic_sources import AcousticSourceLink


class FieldStages:
    """Acoustic and Maxwell wave fields, circuits, fluid and electric body forces (A, E, F).

    Methods of CoupledSimulator (mixed in, so state lives on the simulator).
    """

    def register_acoustic_wavefield(self, field_id, field):
        """Register a separate linear pressure/air-velocity wave subdomain."""
        if not isinstance(field_id,str) or not field_id:
            raise ValueError('invalid acoustic wavefield id')
        if not isinstance(field,AcousticWaveField3D):
            raise TypeError('expected AcousticWaveField3D')
        if field_id in self.acoustic_wavefields:
            raise ValueError('duplicate acoustic wavefield')
        self.acoustic_wavefields[field_id]=field
        return field

    def link_world_audio_to_wavefield(self, field_id, origin_m,
                                      *, gain_pa_per_pa_m=1.):
        """Map new World.emit events once to pressure pulses in a finite 3D field.

        Events that existed before registration are excluded by design,
        preventing accidental replay of old audio. Both this source
        interpretation and its conversion gain are explicit and opt-in.
        """
        if field_id not in self.acoustic_wavefields:
            raise ValueError('unknown acoustic wavefield')
        if field_id in self.acoustic_source_links:
            raise ValueError('duplicate acoustic source link')
        link=AcousticSourceLink(field_id,origin_m,gain_pa_per_pa_m,
                                event_cursor=len(self.world.acoustics.events))
        self.acoustic_source_links[field_id]=link
        return link

    def _acoustic_wave_step(self,dt):
        for f in self.acoustic_wavefields.values():f.required_substeps(dt)
        # Collect all candidate updates before advancing any acoustic field.
        # Sources are added at the caller-step boundary. Sub-cell geometry,
        # continuous source forcing and frequency-dependent calibrated
        # emission remain future work.
        for key,link in self.acoustic_source_links.items():
            field=self.acoustic_wavefields[key]
            events=self.world.acoustics.events
            if len(events)<link.event_cursor:
                raise RuntimeError('acoustic event history was pruned; cannot preserve exactly-once delivery')
            end=link.event_cursor
            while end<len(events) and events[end].emit_time<=self.world.time+1e-12:
                event=events[end]
                point=link.cell_for(event.source,field)
                if (point is not None and math.isfinite(float(event.amplitude_pa_m))
                    and event.amplitude_pa_m>=0 and
                    math.isfinite(float(event.frequency_hz))
                    and math.isfinite(float(event.duration_s))
                    and event.frequency_hz>0 and event.duration_s>0):
                    before=field.energy_j
                    field.add_pressure_pulse(point,event.amplitude_pa_m*link.gain_pa_per_pa_m)
                    delta=field.energy_j-before
                    link.source_energy_j+=delta
                    link.deposited_events+=1
                    self.diagnostics.acoustic_wave_source_energy_j+=delta
                    self.diagnostics.acoustic_wave_source_events+=1
                elif point is not None:
                    raise ValueError('invalid acoustic source amplitude or duration')
                end+=1
            link.event_cursor=end
        for f in self.acoustic_wavefields.values():f.step(dt)

    def register_maxwell(self, field_id, field):
        """Register source-free periodic electromagnetic subdomain."""
        if not isinstance(field_id,str) or not field_id:
            raise ValueError('invalid Maxwell field id')
        if not isinstance(field,PeriodicMaxwell3D):
            raise TypeError('expected a PeriodicMaxwell3D field')
        if field_id in self.maxwell_fields:
            raise ValueError('duplicate Maxwell field')
        self.maxwell_fields[field_id]=field
        return field

    def _maxwell_step(self,dt):
        # Ensure all field CFLs can be met before mutating the first owner.
        for f in self.maxwell_fields.values():
            f.required_substeps(dt)
        for f in self.maxwell_fields.values():
            f.step(dt)
    def _circuit_step(self,dt):
        if self.circuit is not None:
            _,_,joule=self.circuit.solve()
            self.diagnostics.electro_joule_j+=sum(joule.values())*dt
            for (_,_,index),watts in joule.items():
                if index in self.circuit_heat_map:
                    self.thermal[self.circuit_heat_map[index]].add_energy(watts*dt)
    def _fluid_forces(self,dt):
        if self.water is None:return
        w=self.water; ox,oy=self.water_origin_xy
        for b in self.world.mechanics.bodies.values():
            if b.static:continue
            ix=int(np.floor((b.position[0]-ox)/w.dx));iy=int(np.floor((b.position[1]-oy)/w.dx))
            if not (0<=ix<w.depth.shape[0] and 0<=iy<w.depth.shape[1]):continue
            water_level=w.terrain[ix,iy]+w.depth[ix,iy]
            if b.id in self.world.geometry:
                force=1000.*9.80665*voxel_displaced_volume(b,self.world.geometry[b.id],water_level)
            else:
                force=w.sphere_buoyancy(b.radius,b.position[2],water_level)
            if force>0:
                b.force[2]+=force
                b.force-=min(1.,force/max(b.mass*9.80665,1e-12))*3.*b.velocity
    def _charged_body_forces(self):
        from systema.e_electromagnetism.electromagnetism import electric_force
        bodies=[b for b in self.world.mechanics.bodies.values() if b.charge!=0]
        for i,a in enumerate(bodies):
            for b in bodies[i+1:]:
                f=electric_force(a.charge,b.charge,b.position-a.position)
                if not a.static:a.force-=f
                if not b.static:b.force+=f
