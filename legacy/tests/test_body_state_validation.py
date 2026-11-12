"""K01: corrupt dynamic state must fail before entering a solver or snapshot restore."""
import math
import pytest
from systema.k_mechanics.mechanics import Body
from systema.w_world.world import World

@pytest.mark.parametrize("field,value", [
    ("position",(0.,math.nan,0.)),
    ("velocity",(math.inf,0.,0.)),
    ("angular_velocity",(0.,0.,-math.inf)),
    ("force",(0.,math.nan,0.)),
    ("torque",(0.,0.)),
    ("temperature",0.),
    ("temperature",math.inf),
    ("charge",math.nan),
])
def test_invalid_body_state_rejected(field,value):
    with pytest.raises(ValueError):
        Body("invalid",**{field:value})

def test_valid_body_snapshot_roundtrip_is_exact():
    b=Body("valid",position=(1.,2.,3.),velocity=(.5,-.25,0.),
           angular_velocity=(0.,0.,.1),temperature=300.,charge=2.)
    assert Body.from_dict(b.as_dict()).as_dict()==b.as_dict()

def test_invalid_snapshot_does_not_mutate_live_world():
    w=World(20261109)
    w.add_body(Body("valid",position=(1.,2.,3.)))
    before=w.to_dict()
    bad=Body.from_dict(w.mechanics.bodies["valid"].as_dict()).as_dict()
    bad["velocity"]=[0.,float("nan"),0.]
    with pytest.raises(ValueError):
        Body.from_dict(bad)
    assert w.to_dict()==before
