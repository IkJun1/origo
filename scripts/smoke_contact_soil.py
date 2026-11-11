#!/usr/bin/env python3
"""A real falling rigid body impacts real soft ground and moves finite soil."""
import json
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.k_mechanics.mechanics import Body

w=World(7);w.enable_terrain(amplitude_m=0.)
sim=CoupledSimulator(w)
sim.register_terrain_water((60,60),(8,8),2.,initial_depth_m=.01)
sim.register_terrain_soil()
sim.register_terrain_sediment(initial_bed_depth_m=.1,erosion_rate_m_s=0.)
sim.enable_terrain_impact_excavation()
z=w.terrain.height(65,65)
w.add_body(Body('falling_tool',(65,65,z+1.2),
                velocity=(0,0,-15),radius=.2,mass=2.,material='granite'))
before=sim.mobile_soil_and_debris_mass_kg()
sim.step(.1,mechanics_substeps=2)
assert sim.diagnostics.terrain_contact_excavations>0
after=sim.mobile_soil_and_debris_mass_kg()
assert abs(after-before)<1e-9
print(json.dumps(dict(impact_excavations=sim.diagnostics.terrain_contact_excavations,
                      detached_soil_kg=w.debris['soil']['mass_kg'],
                      soil_mass_residual_kg=after-before,
                      passed=True),indent=2))
