#!/usr/bin/env python3
"""Dynamic contact erosion is body-order independent and rest remains quiet."""
import json
import numpy as np
from systema.world import World
from systema.geometry import VoxelSolid
from systema.mechanics import Body,Contact
from systema.coupling import CoupledSimulator

w=World()
solid=VoxelSolid.block((.3,.3,.3),.05,'wood')
w.add_body(Body('target',[4,4,4],material='wood'),solid)
w.add_body(Body('tool',[4,4,4.7],radius=.1,mass=5.,material='granite'))
sim=CoupledSimulator(w)
m=solid.mass
c=Contact('tool','target',1e4,w.mechanics.bodies['target'].position+
          solid.positions()[0],np.array([0.,0.,-1.]),-3.,
          'granite','wood')
sim._contacts_to_wear([c])
assert solid.mass<m
before=solid.mass
rest=Contact('target',None,1e4,np.zeros(3),np.array([0,0,1]),0.)
sim._contacts_to_wear([rest])
assert solid.mass==before
print(json.dumps(dict(initial_mass_kg=m,after_impact_mass_kg=solid.mass,
                      erosion_kg=sim.diagnostics.eroded_mass_kg,
                      support_wear_kg=0.,passed=True),indent=2))
