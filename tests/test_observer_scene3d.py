"""3D observer and browser timeline are derived from true World state."""
import json
import threading
import time
from http.client import HTTPConnection

import numpy as np
import pytest

from systema.i_integration.observer_scene import observer_scene
from systema.i_integration.observer_page import PAGE
from systema.i_integration.prototype import create_living_prototype
from systema.i_integration.server import ObserverServer


def call(port, method, path, payload=None):
    conn=HTTPConnection('127.0.0.1',port,timeout=90)
    raw=None if payload is None else json.dumps(payload).encode()
    conn.request(method,path,body=raw,
                 headers={'Content-Type':'application/json'} if payload is not None else {})
    r=conn.getresponse()
    status=r.status
    body=r.read()
    conn.close()
    return status,json.loads(body) if body[:1] in (b'{',b'[') else body


@pytest.fixture
def live():
    srv=ObserverServer(port=0,scene='living')
    t=threading.Thread(target=srv.serve,daemon=True)
    t.start()
    try: yield srv
    finally:
        srv.close()
        t.join(timeout=2)


def test_scene_triangulation_uses_exact_physical_terrain_and_is_read_only():
    sim=create_living_prototype(31)
    snap=sim.to_dict()
    frame=observer_scene(sim,grid_size=13,extent_m=7.)
    t=frame['terrain']
    assert frame['schema']==1
    assert frame['time_s']==0
    assert np.asarray(t['heights_m']).shape==(13,13)
    for x,y in ((0,0),(5,8),(12,12)):
        assert t['heights_m'][x][y]==pytest.approx(sim.world.terrain.height(
            t['origin'][0]+x*t['pitch_m'],t['origin'][1]+y*t['pitch_m']),abs=1e-12)
    assert sim.to_dict()==snap
    assert frame['water']['volume_m3']==pytest.approx(sim.water.volume_m3)
    assert np.allclose(frame['water']['depth_m'],sim.water.depth)


def test_true_voxel_geometry_and_material_colors_are_in_scene():
    sim=create_living_prototype(19)
    frame=observer_scene(sim)
    b={x['id']:x for x in frame['bodies']}
    assert len(frame['plants'])==2 and len(frame['animals'])==1
    assert b['log']['mesh']['revision']==sim.world.geometry['log'].revision
    verts,faces,materials=sim.world.geometry['log'].to_surface_mesh(with_materials=True)
    assert np.allclose(b['log']['mesh']['vertices'],verts)
    assert b['log']['mesh']['triangles']==faces.tolist()
    assert len(b['log']['mesh']['triangle_colors'])==len(faces)
    assert b['log']['position']==pytest.approx(sim.world.mechanics.bodies['log'].position)
    assert all(p['visual_only_foliage'] for p in frame['plants'])
    assert frame['metadata']['physical_voxel_meshes']


def test_removed_voxels_update_scene_even_without_time_step():
    from systema.i_integration.demos.tool_work_prototype import workpiece_face_point
    sim=create_living_prototype(22)
    initial=next(x for x in observer_scene(sim)['bodies'] if x['id']=='log')
    removed=sim.world.engrave('log',workpiece_face_point(sim.world.geometry['log']),
                             .095,1e8,'flint')
    assert removed>0
    after=next(x for x in observer_scene(sim)['bodies'] if x['id']=='log')
    assert after['mesh']['vertices']!=initial['mesh']['vertices'] or (
        after['mesh']['triangles']!=initial['mesh']['triangles'])
    assert after['mesh']['revision']>initial['mesh']['revision']


def test_visual_request_budgets_and_offline_interface():
    sim=create_living_prototype()
    snap=sim.to_dict()
    with pytest.raises(ValueError):observer_scene(sim,grid_size=10000)
    with pytest.raises(ValueError):observer_scene(sim,extent_m=float('nan'))
    assert sim.to_dict()==snap
    for name in ('id="world"','id="playButton"','id="pauseButton"',
                 'id="speed"','id="slowerButton"','id="fasterButton"','id="stepButton"',
                 '/api/tick','/api/scene3d','getContext("webgl"'):
        assert name in PAGE
    for speed in ('.25','.5','1','2','4','8'):
        assert 'value="'+speed+'"' in PAGE
    assert 'cdn.jsdelivr.net' not in PAGE and 'unpkg.com' not in PAGE


def test_tick_only_advances_on_explicit_requests_and_returns_actual_clock(live):
    port=live.http.server_address[1]
    assert call(port,'GET','/api/scene3d')[1]['time_s']==0
    status,receipt=call(port,'POST','/api/tick',{'seconds':.1})
    assert status==200 and receipt['time_s']==pytest.approx(.1)
    assert call(port,'GET','/api/scene3d')[1]['time_s']==pytest.approx(.1)
    time.sleep(.05)
    assert call(port,'GET','/api/scene3d')[1]['time_s']==pytest.approx(.1)


def test_invalid_tick_cannot_modify_world(live):
    port=live.http.server_address[1]
    original=live.sim.to_dict()
    for payload in ({'seconds':0},{'seconds':float('nan')},
                    {'seconds':1.2},{'seconds':.1,'extra':'no'}):
        status,_=call(port,'POST','/api/tick',payload)
        assert status==400
    assert live.sim.to_dict()==original


def test_playback_rolls_bounded_replay_window_to_checkpoint(live):
    live.timeline.max_actions=3
    port=live.http.server_address[1]
    for _ in range(6):
        status,_=call(port,'POST','/api/tick',{'seconds':.01})
        assert status==200
    assert live.sim.world.time==pytest.approx(.06)
    assert len(live.timeline.history)<=2
    status,report=call(port,'POST','/api/replay',{})
    assert status==200 and report['ok']
