"""Recorded contact vectors agree with actual CPU momentum changes."""
# CPU baseline file: CPU per-substep contact records; Chrono counterparts are the tests/test_k0*_chrono_*.py files.
import numpy as np
import pytest

from systema.m_matter.geometry import VoxelSolid
from systema.k_mechanics.mechanics import Body
from systema.w_world.world import World


@pytest.mark.parametrize('voxel,terrain', [(False,False),(True,False),(False,True),(True,True)])
def test_ground_vector_includes_friction_and_full_substep_interval(voxel,terrain):
    world=World(mechanics='cpu')
    world.mechanics.gravity[:]=0.
    if terrain:
        world.enable_terrain(amplitude_m=0.)
    body=world.add_body(Body('fall',(64.,64.,.105),velocity=(2.,0.,-3.),radius=.1),
                        solid=VoxelSolid.block((.2,.2,.2),.1,'iron') if voxel else None)
    before=body.mass*body.velocity.copy()
    contacts=world.step_mechanics(.02,substeps=4)
    assert contacts
    vector=sum((c.impulse_on_a for c in contacts),start=np.zeros(3))
    assert np.allclose(vector,body.mass*body.velocity-before,atol=1e-10,rtol=0.)
    assert vector[0]<0. and vector[2]>0.
    for c in contacts:
        assert c.duration_s==pytest.approx(.005)
        assert 0<=c.substep_index<4
        assert c.geometry_revision_a==body.geometry_revision
        assert c.point_a_local.shape==(3,)


@pytest.mark.parametrize('voxel', [False,True])
def test_pair_contact_vector_has_equal_opposite_effects(voxel):
    world=World(mechanics='cpu')
    world.mechanics.gravity[:]=0.
    world.mechanics.ground_z=-100.
    a=world.add_body(Body('a',(64.,64.,3.),velocity=(5.,2.,0.),radius=.1),
                     solid=VoxelSolid.block((.2,.2,.2),.1,'iron') if voxel else None)
    b=world.add_body(Body('b',(64.23,64.,3.),radius=.1,mass=2.))
    before={x.id:x.mass*x.velocity.copy() for x in (a,b)}
    contacts=world.step_mechanics(.01)
    assert len(contacts)==1
    contact=contacts[0]
    for body in (a,b):
        sign=1. if contact.a==body.id else -1.
        assert np.allclose(sign*contact.impulse_on_a,
                           body.mass*body.velocity-before[body.id],atol=1e-10,rtol=0.)
    assert contact.point_b_local.shape==(3,)
    assert contact.duration_s==.01
