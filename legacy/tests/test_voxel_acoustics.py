"""Finite-speed acoustic visibility must respect occupied voxel shape."""
import numpy as np
import pytest
from systema.a_acoustics.acoustics import Acoustics,Sound
from systema.m_matter.geometry import VoxelSolid
from systema.k_mechanics.mechanics import Body
from systema.w_world.world import World
from systema.i_integration.interfaces import BodyPort
from systema.o_optics.optics import Camera


def setup():
    acoustic=Acoustics(absorption_per_m=0.)
    b=Body('plant_stem',(.35,0,1),radius=.7,material='wood')
    solid=VoxelSolid.block((.1,.1,1.),.1,'wood')
    source=np.array((0.,-3.,1.))
    listener=np.array((0.,3.,1.))
    return acoustic,b,solid,source,listener


def test_voxel_audio_does_not_occlude_empty_space_inside_bounding_sphere():
    a,b,solid,src,dst=setup()
    assert a.occlusion(src,dst,[b])==pytest.approx(.3)  # historical sphere
    assert a.occlusion(src,dst,[b],geometry={b.id:solid})==pytest.approx(1.)
    b.position[0]=0.
    assert a.occlusion(src,dst,[b],geometry={b.id:solid})==pytest.approx(.3)


def test_real_oriented_voxel_audio_occlusion_updates_on_rotation():
    a,b,_,src,dst=setup()
    b.position[:]=[0,0,1]
    solid=VoxelSolid.block((.6,.1,.1),.1,'wood')
    # The straight beam intersects a ray through its center in any orientation.
    assert a.occlusion(src,dst,[b],geometry={b.id:solid})==pytest.approx(.3)
    b.position[0]=.2
    b.orientation=np.array([1.,0.,0.,0.])
    assert a.occlusion(src,dst,[b],geometry={b.id:solid})==pytest.approx(.3)
    b.orientation=np.array([np.cos(np.pi/4),0,0,np.sin(np.pi/4)])
    assert a.occlusion(src,dst,[b],geometry={b.id:solid})==pytest.approx(1.)


def test_audio_pressure_at_uses_real_voxel_geometry():
    a,b,solid,src,dst=setup()
    sound=Sound(src,emit_time=0.,frequency_hz=250.,amplitude_pa_m=2.,duration_s=.2)
    a.emit(sound)
    times=np.linspace(0.,.4,4000)
    old=a.pressure_at(dst,times,[b])
    actual=a.pressure_at(dst,times,[b],geometry={b.id:solid})
    assert np.max(np.abs(actual))==pytest.approx(np.max(np.abs(old))/.3,rel=.001)


def test_bodyport_audio_uses_collider_geometry_in_world():
    w=World()
    w.mechanics.ground_z=-100.
    solid=VoxelSolid.block((.1,.1,1.),.1,'wood')
    w.add_body(Body('stem',(64.35,64,1),material='wood'),solid)
    w.add_body(Body('emitter',(64,61,1),radius=.1))
    w.add_body(Body('receiver',(64,67,1),radius=.1))
    w.emit((64,61,1),250.,2.,.2)
    p=BodyPort(w,'receiver')
    camera=Camera((64,66,2),(64,64,1),width=8,height=6)
    actual=p.observe(camera,audio_duration=.04,audio_sample_rate=8000).audio_pressure_pa
    old=w.acoustics.pressure_at(w.mechanics.bodies['receiver'].position,
                             w.time+np.arange(320)/8000,
                             list(w.mechanics.bodies.values()))
    assert np.max(abs(actual))>0
    assert np.max(abs(actual))==pytest.approx(np.max(abs(old))/.3,rel=.05)


def test_source_body_and_receiver_body_never_self_block():
    a,b,solid,src,dst=setup()
    b.position[:]=src
    assert a.occlusion(src,dst,[b],geometry={b.id:solid})==1.
    b.position[:]=dst
    assert a.occlusion(src,dst,[b],geometry={b.id:solid})==1.
