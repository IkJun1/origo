"""Interactive observer is a privileged loopback-only end-to-end app."""
from http.client import HTTPConnection
from urllib.request import urlopen
from urllib.error import HTTPError
import os
import json
import threading
import pytest

from systema.i_integration.server import ObserverServer


def request(port,method,path,body=None):
    conn=HTTPConnection('127.0.0.1',port,timeout=90)
    payload=None if body is None else json.dumps(body).encode()
    headers={'Content-Type':'application/json'} if payload is not None else {}
    conn.request(method,path,body=payload,headers=headers)
    resp=conn.getresponse()
    status=resp.status
    raw=resp.read()
    conn.close()
    return status,raw


@pytest.fixture
def live_server():
    server=ObserverServer(port=0,scene='living')
    thread=threading.Thread(target=server.serve,daemon=True)
    thread.start()
    try:
        yield server.http.server_address[1]
    finally:
        server.close()
        thread.join(timeout=2)


def test_living_observer_exposes_actual_rgb_and_terrain_map(live_server):
    port=live_server
    status,png=request(port,'GET','/api/camera')
    assert status==200 and png[:8]==b'\x89PNG\r\n\x1a\n'
    status,raw=request(port,'GET','/api/state')
    state=json.loads(raw)
    assert status==200 and state['scene']=='living'
    assert state['backend']==os.environ.get('SYSTEMA_MECHANICS','chrono')
    assert state['plants'] and state['animals']
    assert state['budgets']['carbon_kg']>0
    status,raw=request(port,'GET','/api/map')
    terrain=json.loads(raw)
    assert status==200 and len(terrain['heights'])==16
    assert terrain['bodies']


def test_living_observer_save_resume_and_atomic_advance(live_server):
    port=live_server
    status,raw=request(port,'GET','/api/state')
    original=json.loads(raw)
    assert original['time_s']==0.
    assert request(port,'POST','/api/checkpoint',{})[0]==200
    assert request(port,'POST','/api/step',{'seconds':.1})[0]==200
    t=json.loads(request(port,'GET','/api/state')[1])
    assert t['time_s']==pytest.approx(.1)
    assert t['budgets']==pytest.approx(original['budgets'],abs=1e-8)
    assert request(port,'POST','/api/restore',{})[0]==200
    restored=json.loads(request(port,'GET','/api/state')[1])
    assert restored['time_s']==0.
    assert restored['budgets']==original['budgets']
    assert request(port,'POST','/api/goal',{'animal_id':'deer_1',
                                           'target_xy':[66.,66.]})[0]==200
    assert request(port,'POST','/api/reset',{})[0]==200
    assert json.loads(request(port,'GET','/api/state')[1])['time_s']==0.


def test_living_observer_refuses_invalid_commands_without_mutation(live_server):
    port=live_server
    initial=json.loads(request(port,'GET','/api/state')[1])
    assert request(port,'POST','/api/step',{'seconds':10})[0]==400
    assert request(port,'POST','/api/step',{'seconds':float('nan')})[0]==400
    assert request(port,'POST','/api/engrave',{'id':'young_tree',
                                              'energy_j':1e7})[0]==400
    assert request(port,'POST','/api/goal',{'animal_id':'deer_1',
                                          'target_xy':[float('nan'),62.]})[0]==400
    assert request(port,'POST','/api/force',{'id':'observer',
                                           'force':[0,0,100]})[0]==400
    assert request(port,'POST','/api/restore',{})[0]==400
    assert json.loads(request(port,'GET','/api/state')[1])['time_s']==initial['time_s']


def test_non_loopback_debug_binding_is_rejected():
    with pytest.raises(ValueError,match='loopback'):
        ObserverServer(host='0.0.0.0',port=0,scene='living')
