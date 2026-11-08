"""Check no spurious resting-contact wear and symmetric impact eligibility."""
import numpy as np
import pytest
from systema.coupling import CoupledSimulator
from systema.world import World
from systema.mechanics import Body,Contact
from systema.geometry import VoxelSolid


def _world():
    w=World(6)
    wood=VoxelSolid.block((.4,.4,.4),.05,'wood')
    w.add_body(Body('wood',[5,5,5],material='wood'),wood)
    w.add_body(Body('stone',[5,5,5.6],material='granite',radius=.2,mass=2.))
    return CoupledSimulator(w)


def test_static_support_impulse_does_not_wear():
    sim=_world()
    shape=sim.world.geometry['wood']
    before=shape.to_dict()
    c=Contact('wood',None,1e4,np.array([5.,5.,4.8]),
              np.array([0.,0.,1.]),0.,'wood','soil')
    sim._contacts_to_wear([c]*10)
    assert sim.diagnostics.eroded_mass_kg==0.
    assert shape.to_dict()==before


def test_sphere_impactor_erodes_target_even_when_target_is_body_b():
    sim=_world()
    w=sim.world
    wood=w.geometry['wood']
    # Position a contact exactly at the center of an occupied surface cell.
    local=wood.positions()[0]
    position=w.mechanics.bodies['wood'].position+local
    previous=wood.mass
    c=Contact('stone','wood',1e4,position,np.array([0,0,-1.]),-3.,
              'granite','wood')
    sim._contacts_to_wear([c])
    assert sim.diagnostics.eroded_mass_kg>0
    assert wood.mass<previous


def test_nonfinite_impact_data_fails_loudly_before_shape_mutation():
    sim=_world();solid=sim.world.geometry['wood']
    old=solid.to_dict()
    c=Contact('wood',None,10.,np.zeros(3),np.array([0,0,1]),float('nan'))
    with pytest.raises(FloatingPointError,match='nonfinite'):
        sim._contacts_to_wear([c])
    assert solid.to_dict()==old


def test_low_speed_collision_does_not_emit_sound():
    w=World(14)
    w.add_body(Body('resting',[5.,5.,.1],radius=.1))
    sim=CoupledSimulator(w)
    # A zero-speed support impulse is real but not an acoustic impulse event.
    for _ in range(10):
        sim.step(.001)
    assert len(w.acoustics.events)==0
