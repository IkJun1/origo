#!/usr/bin/env python3
"""Mechanical shape split and independent thermal/mixture owner bookkeeping."""
import json
import numpy as np
from systema.w_world.world import World
from systema.m_matter.geometry import VoxelSolid
from systema.k_mechanics.mechanics import Body
from systema.connections.coupling import CoupledSimulator
from systema.c_chemistry.chemistry import Mixture

world=World(7)
world.mechanics.ground_z=-100.
solid=VoxelSolid.block((.4,.1,.1),.1,'wood')
world.add_body(Body('beam',[3,3,3],material='wood'),solid,
               mixture=Mixture({'WOOD':5.,'O2':10.},energy_j=150.))
sim=CoupledSimulator(world)
thermal=sim.register_thermal('beam')
thermal.temp_k=410.
energy=thermal.energy_j
children=sim.fracture_thermal('beam',(0.,0.,0.),(1.,0.,0.),1e15)
assert len(children)==2
after=sum(sim.thermal[k].energy_j for k in children)
assert abs(energy-after)<1e-8
assert 'beam' not in sim.world.mechanics.bodies
print(json.dumps(dict(children=children,thermal_energy_j=after,
                      energy_residual_j=after-energy,successful=True),indent=2))
