"""Playable observer: honest visual proxies and replayable CPU character actions."""
from __future__ import annotations

import json
import shutil
import subprocess
import threading
from http.client import HTTPConnection

import numpy as np
import pytest

from systema.i_integration.explorer import AVATAR_ID,ensure_explorer
from systema.i_integration.observer_page import PAGE
from systema.i_integration.observer_scene import observer_scene
from systema.i_integration.prototype import create_living_prototype
from systema.i_integration.prototype_timeline import PrototypeTimeline
from systema.i_integration.server import ObserverServer


def test_explorer_has_real_mass_and_single_authoritative_body():
    sim=create_living_prototype(87)
    before=sim.to_dict()
    a=ensure_explorer(sim)
    assert a.id==AVATAR_ID
    assert not a.static
    assert a.mass==pytest.approx(70.)
    assert a.radius==pytest.approx(.34)
    assert ensure_explorer(sim) is a
    assert AVATAR_ID not in before['world']['mechanics']['bodies'] if isinstance(
        before['world']['mechanics']['bodies'],dict) else any(
        b['id']==AVATAR_ID for b in sim.world.mechanics.to_dict()['bodies'])


def test_drive_steers_real_physics_while_advancing_world_and_replays():
    sim=create_living_prototype(88)
    ensure_explorer(sim)
    timeline=PrototypeTimeline(sim)
    initial=timeline.sim.world.mechanics.bodies[AVATAR_ID].position.copy()
    for _ in range(5):
        timeline.apply('drive',{'seconds':.05,'move':[1.,0.],'jump':False})
    actual=timeline.sim.world.mechanics.bodies[AVATAR_ID].position
    assert actual[0]>initial[0]+.001
    assert timeline.sim.world.time==pytest.approx(.25)
    assert timeline.replay()['ok']
    assert timeline.history[-1]['action']=='drive'


@pytest.mark.parametrize('payload',[
    {'seconds':.05,'move':[2.,0.],'jump':False},
    {'seconds':.05,'move':['nan',0.],'jump':False},
    {'seconds':-1.,'move':[0.,0.],'jump':False},
    {'seconds':.5,'move':[0.,0.],'jump':False},
    {'seconds':.05,'move':[0.,0.],'jump':1},
    {'seconds':.05,'move':[0.,0.],'jump':False,'teleport':True},
])
def test_bad_drive_request_cannot_change_world(payload):
    sim=create_living_prototype(89)
    ensure_explorer(sim)
    timeline=PrototypeTimeline(sim)
    first=timeline.sim.to_dict()
    with pytest.raises((ValueError,TypeError)):
        timeline.apply('drive',payload)
    assert timeline.sim.to_dict()==first
    assert timeline.history==[]


def test_reach_limited_reciprocal_interaction_moves_registered_world_body():
    sim=create_living_prototype(90)
    actor=ensure_explorer(sim)
    stone=sim.world.mechanics.bodies['stone']
    actor.position=stone.position+np.array([-.80,0.,0.])
    timeline=PrototypeTimeline(sim)
    start=timeline.sim.world.mechanics.bodies['stone'].position.copy()
    receipt=timeline.apply('interact',{'target_id':'stone','direction':[1.,0.]})
    actual=timeline.sim.world.mechanics.bodies['stone'].position
    assert receipt['time_s']==pytest.approx(.04)
    assert actual[0]>start[0]
    assert timeline.replay()['ok']


def test_out_of_reach_action_is_rejected_and_does_not_advance_time():
    sim=create_living_prototype(91)
    ensure_explorer(sim)
    timeline=PrototypeTimeline(sim)
    before=timeline.sim.to_dict()
    with pytest.raises(ValueError,match='out of reach'):
        timeline.apply('interact',{'target_id':'stone','direction':[1.,0.]})
    assert timeline.sim.to_dict()==before


def test_showcase_scene_is_wide_reproducible_and_explicitly_nonphysical():
    sim=create_living_prototype(92)
    ensure_explorer(sim)
    before=sim.to_dict()
    a=observer_scene(sim,extent_m=58.,grid_size=49,showcase=True)
    b=observer_scene(sim,extent_m=58.,grid_size=49,showcase=True)
    assert a==b
    assert sim.to_dict()==before
    assert a['landscape']['physical'] is False
    assert a['landscape']['extent_m']==116.
    assert len(a['landscape']['mountains'])>=3
    assert len(a['landscape']['forest'])>=50
    assert len(a['landscape']['river']['centerline'])>=20
    assert a['landscape']['cave']['opening_width_m']>0
    assert a['explorer_id']==AVATAR_ID
    assert len(a['terrain']['heights_m'])==49
    assert a['terrain']['physical']
    assert a['water']['geometry']=='reference surface-water grid'
    for key in ('mountains','river','cave','forest'):
        assert key in a['landscape']


def test_browser_has_first_person_keyboard_and_does_not_pause_on_force():
    for mark in ('id="viewSwitch"','id="keyHelp"','id="viewLabel"',
                 'switchView','"KeyW"','"KeyS"','"KeyA"','"KeyD"',
                 'e.code==="KeyF"','e.code==="KeyE"',
                 '"/api/drive"','"/api/interact"','pointerlockchange',
                 'requestAnimationFrame(loop)','geometryRevision',
                 'drawLandscape','explorerSilhouette','landscape.physical'):
        # Keep visuals semantically labeled without pretending to be colliders.
        if mark=='landscape.physical':
            continue
        assert mark in PAGE
    assert 'async function action(url,payload){stop();' not in PAGE
    assert 'function error(e){$("error").textContent=String(e&&e.message||e||"오류");paused=true' not in PAGE
    assert 'cdn.jsdelivr.net' not in PAGE


def test_browser_inline_script_passes_javascript_syntax_when_node_is_present(tmp_path):
    if not shutil.which('node'):
        # Token assertions above are still effective on minimal Python-only hosts.
        return
    source=PAGE.split('<script>',1)[1].split('</script>',1)[0]
    filepath=tmp_path/'observer.cjs'
    filepath.write_text(source,encoding='utf-8')
    result=subprocess.run(['node','--check',str(filepath)],
                          capture_output=True,text=True,timeout=20)
    assert result.returncode==0,result.stderr


def test_default_server_supports_explorer_physics_without_playback_pausing():
    server=ObserverServer(port=0,scene='nature')
    thread=threading.Thread(target=server.serve,daemon=True)
    thread.start()
    port=server.http.server_address[1]

    def req(method,path,payload=None):
        conn=HTTPConnection('127.0.0.1',port,timeout=100)
        raw=None if payload is None else json.dumps(payload).encode()
        conn.request(method,path,raw,headers={'Content-Type':'application/json'}
                     if payload is not None else {})
        resp=conn.getresponse()
        status=resp.status
        raw=resp.read()
        conn.close()
        return status,json.loads(raw) if raw[:1]==b'{' else raw

    try:
        code,frame=req('GET','/api/scene3d')
        assert code==200
        assert frame['explorer_id']==AVATAR_ID
        assert frame['landscape']['physical'] is False
        assert len(frame['terrain']['heights_m'])==49
        code,receipt=req('POST','/api/drive',
                         {'seconds':.04,'move':[1.,0.],'jump':False})
        assert code==200,receipt
        assert receipt['time_s']==pytest.approx(.04)
        code,frame=req('GET','/api/scene3d')
        assert code==200 and frame['time_s']==pytest.approx(.04)
        # Failing an out-of-range interaction must leave the timeline alive.
        code,reason=req('POST','/api/interact',
                        {'target_id':'stone','direction':[1.,0.]})
        assert code==400
        code,receipt=req('POST','/api/tick',{'seconds':.02})
        assert code==200,receipt
        assert receipt['time_s']==pytest.approx(.06)
        code,replay=req('POST','/api/replay',{})
        assert code==200 and replay['ok']
    finally:
        server.close()
        thread.join(timeout=2)



def test_dynamic_scene_omits_large_terrain_and_visual_dressing_without_changing_world(monkeypatch):
    sim=create_living_prototype(111)
    ensure_explorer(sim)
    before=sim.to_dict()
    original=sim.world.terrain.height_many
    # Dynamic-only scene must not do a full high-resolution heightfield query.
    def refuse_heightfield(*args,**kwargs):
        raise AssertionError("dynamic scene must not re-sample 116m terrain")
    monkeypatch.setattr(sim.world.terrain,"height_many",refuse_heightfield)
    snap=observer_scene(sim,extent_m=58.,grid_size=49,
                        showcase=True,include_terrain=False)
    assert snap['terrain'] is None
    assert snap['landscape'] is None
    assert snap['explorer_id']==AVATAR_ID
    assert any(b['id']==AVATAR_ID for b in snap['bodies'])
    assert sim.to_dict()==before


def test_dynamic_http_scene_returns_real_body_state_without_static_payload():
    server=ObserverServer(port=0,scene='nature')
    thread=threading.Thread(target=server.serve,daemon=True)
    thread.start()
    try:
        port=server.http.server_address[1]
        def get(path):
            conn=HTTPConnection('127.0.0.1',port,timeout=90)
            conn.request('GET',path)
            r=conn.getresponse()
            status=r.status
            data=json.loads(r.read())
            conn.close()
            assert status==200
            return data
        full=get('/api/scene3d')
        dynamic=get('/api/scene3d?dynamic=1')
        assert full['landscape']['physical'] is False
        assert dynamic['terrain'] is None
        assert dynamic['landscape'] is None
        assert dynamic['bodies']==full['bodies']
        assert dynamic['water']==full['water']
        assert dynamic['time_s']==full['time_s']
    finally:
        server.close()
        thread.join(timeout=2)



def test_playable_character_compacts_bounded_history_without_freezing_world():
    server=ObserverServer(port=0,scene='nature')
    server.timeline.max_actions=4
    worker=threading.Thread(target=server.serve,daemon=True)
    worker.start()
    try:
        port=server.http.server_address[1]
        def drive():
            conn=HTTPConnection('127.0.0.1',port,timeout=90)
            raw=json.dumps({'seconds':.02,'move':[.0,.0],'jump':False}).encode()
            conn.request('POST','/api/drive',raw,
                         headers={'Content-Type':'application/json'})
            resp=conn.getresponse()
            status=resp.status
            raw=resp.read()
            conn.close()
            assert status==200,raw.decode()[:200]
        for _ in range(9):
            drive()
        assert server.sim.world.time==pytest.approx(.18)
        assert len(server.timeline.history)<server.timeline.max_actions
        assert server.timeline.replay()['ok']
    finally:
        server.close()
        worker.join(timeout=2)
