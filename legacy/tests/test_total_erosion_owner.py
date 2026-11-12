"""Complete erosion must not silently orphan coupled material/energy state."""
import pytest
from systema.w_world.world import World
from systema.k_mechanics.mechanics import Body,Contact
from systema.m_matter.geometry import VoxelSolid
from systema.connections.coupling import CoupledSimulator


def setup(with_thermal=False):
    world=World(7)
    solid=VoxelSolid.block((.05,.05,.05),.05,'wood')
    world.add_body(Body('fuel',[2.,2.,2.],material='wood'),solid)
    sim=CoupledSimulator(world)
    if with_thermal:sim.register_thermal('fuel')
    return sim


def test_full_erosion_without_external_owners_deletes_body_and_keeps_debris():
    sim=setup()
    m=sim.world.geometry['fuel'].mass
    local=sim.world.geometry['fuel'].positions()[0]
    removed=sim.world.engrave('fuel',local,.2,1e15,'iron')
    assert removed==pytest.approx(m)
    assert 'fuel' not in sim.world.mechanics.bodies
    assert 'fuel' not in sim.world.geometry
    assert sim.world.debris['wood']['mass_kg']==pytest.approx(m)


def test_full_erosion_with_thermal_owner_is_rejected_before_mutation():
    sim=setup(with_thermal=True)
    original=sim.world.to_dict()
    local=sim.world.geometry['fuel'].positions()[0]
    with pytest.raises(RuntimeError,match='orphan coupled'):
        sim.world.engrave('fuel',local,.2,1e15,'iron')
    assert sim.world.to_dict()==original
    assert sim.thermal['fuel'].mass>0
    assert 'fuel' in sim.world.geometry


def test_contact_driven_total_erosion_cannot_orphan_thermal_owner():
    sim=setup(with_thermal=True)
    body=sim.world.mechanics.bodies['fuel']
    center=sim.world.geometry['fuel'].positions()[0]
    point=body.position+center
    sim.world.add_body(Body('impact',[2.,2.,2.4],radius=.2,material='iron',mass=5.))
    c=Contact('impact','fuel',1e5,point,(0.,0.,-1.),-5.,'iron','wood')
    before=sim.world.geometry['fuel'].to_dict()
    with pytest.raises(RuntimeError,match='orphan coupled'):
        sim._contacts_to_wear([c])
    assert sim.world.geometry['fuel'].to_dict()==before
    assert 'fuel' in sim.thermal


def test_direct_geometry_callback_exception_keeps_occupied_cells():
    solid=VoxelSolid.block((.05,.05,.05),.05,'wood')
    copy=solid.to_dict()
    def reject():
        raise RuntimeError('external owner refuses')
    with pytest.raises(RuntimeError,match='external owner'):
        solid.removed_volume_ball(solid.positions()[0],.2,1e15,1e12,on_empty=reject)
    assert solid.to_dict()==copy
