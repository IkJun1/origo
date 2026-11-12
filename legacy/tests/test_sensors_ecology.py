import numpy as np
import pytest
from systema.o_optics.optics import Camera,refract,fresnel_schlick
from systema.a_acoustics.acoustics import Acoustics,Sound
from systema.k_mechanics.mechanics import Body
from systema.g_ecology.ecology import Ecology,Animal,AnimalController
from systema.w_world.world import World
from systema.i_integration.interfaces import BodyPort
from systema.vec import v3

def test_camera_rgb_and_occlusion():
    b=Body('target',v3(0,0,1),v3(),.6,1,'granite')
    cam=Camera((0,-4,2),(0,0,1),width=40,height=30)
    rgb=cam.render([b]);bg=cam.render([])
    assert rgb.shape==(30,40,3)
    assert rgb.dtype==np.uint8
    assert np.count_nonzero(rgb!=bg)>0

def test_optical_refraction_and_fresnel():
    d=refract((0,0,-1),(0,0,1),1.,1.5)
    assert np.allclose(d,[0,0,-1])
    assert 0<fresnel_schlick(1,1.,1.5)<.1
    assert refract((1,0,.01),(0,0,1),1.5,1.) is None

def test_audio_travel_and_occlusion():
    a=Acoustics(speed=340.,absorption_per_m=0)
    e=Sound(v3(0,0,0),0.,100.,1.,.3)
    a.emit(e)
    assert a.delay(e,(34,0,0))==pytest.approx(.1)
    times=np.linspace(0,.4,4001)
    signal=a.pressure_at((34,0,0),times)
    assert np.allclose(signal[times<.1],0)
    assert abs(signal).max()==pytest.approx(1/34,rel=.05)
    obs=Body('obs',v3(17,0,0),radius=1.)
    o=a.pressure_at((34,0,0),times,[obs])
    assert np.max(abs(o))<np.max(abs(signal))*.35

def test_plant_growth_and_microbe_decay():
    e=Ecology()
    for _ in range(30):e.day(293.,.01)
    assert e.vegetation_kg>0 and e.detritus_kg>=0 and e.decomposer_kg>0
    assert e.exposed>=0 and e.infected>=0

def test_animal_rule_based_and_mount():
    a=Animal('horse','horse',v3(1,1,0),familiarity=.8)
    c=AnimalController()
    assert c.mount(a,70,500)
    assert c.select(a)=='carry'
    a2=Animal('deer','deer',v3(0,0,0))
    assert c.select(a2,threat_distance=1)=='flee'

def test_body_port_cannot_return_ground_truth():
    w=World();w.add_body(Body('human',v3(20,20,2)))
    sensor=BodyPort(w,'human')
    sensor.apply_force((0,0,1))
    f=sensor.observe(Camera((20,16,2),(20,20,2),width=12,height=10))
    assert f.rgb.shape==(10,12,3)
    assert 'material' not in vars(f)
    assert 'entity_ids' not in vars(f)
