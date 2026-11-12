"""Reference scenario with independent physics, environment and sensors."""
from __future__ import annotations
import numpy as np
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body
from systema.vec import v3
from systema.m_matter.geometry import VoxelSolid
from systema.c_chemistry.chemistry import Mixture
from systema.connections.coupling import CoupledSimulator
from systema.f_fluids.fluids import SurfaceWater
from systema.e_electromagnetism.electromagnetism import DCCircuit
from systema.g_ecology.ecology import Animal

def create_demo(seed=42):
    w=World(seed)
    w.add_body(Body('stone',v3(64,64,1.9),v3(0,0,0),.27,1.8,'flint'))
    w.add_body(Body('wood',v3(64.8,64.5,.32),v3(),.30,1.0,'wood',True),
               solid=VoxelSolid.block([.50,.50,.50],.05,'wood'),
               mixture=Mixture({'WOOD':2.,'O2':15.}))
    w.add_body(Body('human_body_test_port',v3(63,62,1.2),v3(),.22,70.,'flesh',True))
    w.animals['horse_1']=Animal('horse_1','horse',v3(65,66,.9),familiarity=.7)
    sim=CoupledSimulator(w)
    sim.register_thermal('wood',area=1.)
    sim.thermal['wood'].temp_k=650.0
    sim.water=SurfaceWater.flat(12,12,dx=.5)
    sim.water.depth[3:6,3:6]=.2
    sim.circuit=DCCircuit();sim.circuit.fix_voltage('positive',3);sim.circuit.fix_voltage('negative',0)
    sim.circuit.add_resistor('positive','middle',100)
    sim.circuit.add_resistor('middle','negative',200)
    w.emit(v3(64,64,1),420,.08,.5)
    return sim
