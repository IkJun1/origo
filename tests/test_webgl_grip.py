"""WebGL gripper overlays use true constraint anchors, not fake meshes."""
import json
import threading
from http.client import HTTPConnection
import numpy as np
from systema.i_integration.server import ObserverServer
from systema.i_integration.observer_page import PAGE
from systema.i_integration.observer_scene import observer_scene
from systema.i_integration.demos.living_gripper_demo import make_living_gripper_world
from systema.i_integration.interfaces import BodyPort
from systema.k_mechanics.voxel_contacts import rotation_matrix


def test_real_grip_is_reported_as_actual_world_surface_points():
    sim=make_living_gripper_world()
    world=sim.world
    assert observer_scene(sim)['grasps']==[]
    BodyPort(world,'actor_body').command_gripper('close')
    scene=observer_scene(sim)
    assert len(scene['grasps'])==1
    visual=scene['grasps'][0]
    grasp=world.mechanics.grasps[0]
    a=world.mechanics.bodies[grasp.a]
    b=world.mechanics.bodies[grasp.b]
    assert visual['physical']
    assert np.allclose(visual['anchor_a_world_m'],
                       a.position+rotation_matrix(a.orientation)@grasp.anchor_a_local)
    assert np.allclose(visual['anchor_b_world_m'],
                       b.position+rotation_matrix(b.orientation)@grasp.anchor_b_local)
    before=world.to_dict()
    observer_scene(sim)
    assert before==world.to_dict()


def test_webgl_contains_physical_gripper_buttons_and_line_renderer():
    for token in ('closeGrip','pushGrip','openGrip','verifyGrip',
                  'latest.grasps','/api/grip','/api/local-force'):
        assert token in PAGE


def test_live_webgl_scene_updates_after_closed_and_open_grip():
    server=ObserverServer(port=0,scene='living-gripper')
    worker=threading.Thread(target=server.serve,daemon=True)
    worker.start()
    try:
        port=server.http.server_address[1]
        def call(method,path,data=None):
            conn=HTTPConnection('127.0.0.1',port,timeout=90)
            payload=None if data is None else json.dumps(data).encode()
            conn.request(method,path,payload,headers={'Content-Type':'application/json'} if payload else {})
            response=conn.getresponse()
            raw=response.read()
            status=response.status
            conn.close()
            assert status==200,(status,raw[:100])
            return json.loads(raw)
        assert call('GET','/api/scene3d')['grasps']==[]
        call('POST','/api/grip',{'actor_id':'actor_body','command':'close'})
        assert len(call('GET','/api/scene3d')['grasps'])==1
        call('POST','/api/grip',{'actor_id':'actor_body','command':'open'})
        assert call('GET','/api/scene3d')['grasps']==[]
    finally:
        server.close()
        worker.join(timeout=2)
