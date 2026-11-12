#!/usr/bin/env python3
"""Measured body sensible heat pays for finite snowmelt and actual runoff."""
import json
from systema.w_world.world import World
from systema.connections.coupling import CoupledSimulator
from systema.k_mechanics.mechanics import Body
from systema.connections.transaction import closed_budgets
from systema.t_thermal.snow_thermal import MELT_J_PER_M3

w=World(64);w.enable_terrain(amplitude_m=0.)
sim=CoupledSimulator(w)
sim.register_terrain_water((60,60),(6,6),2.,initial_depth_m=.005)
sim.register_terrain_soil(infiltration_m_s=0.)
sim.register_hydrologic_cycle(initial_atmospheric_water_m3=0.)
snow=sim.register_snowpack(initial_swe_depth_m=.03,melt_rate_m_s_k=0.)
z=w.terrain.height(65.,65.)
w.add_body(Body('hot',(65,65,z+.15),radius=.15,static=True,
                temperature=333.,material='iron',mass=5.))
node=sim.register_thermal('hot',area=.02)
sim.link_snow_thermal_melt('hot',(2,2),conductance_w_k=350.,reach_m=.01)
start=node.energy_j
water_before=closed_budgets(sim)['water_m3']
sim._snow_heat_step(2.)
q=start-node.energy_j
assert q>0.
assert abs(snow.linked_thermal_melt_j-q)<1e-7
assert abs(closed_budgets(sim)['water_m3']-water_before)<1e-11
assert abs(q-snow.total_melt_m3*MELT_J_PER_M3)<1e-7
print(json.dumps(dict(melted_volume_m3=snow.total_melt_m3,
                      body_energy_loss_j=q,
                      heat_error_j=q-snow.linked_thermal_melt_j,
                      water_budget_residual_m3=closed_budgets(sim)['water_m3']-water_before,
                      passed=True),indent=2))
