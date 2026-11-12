"""Web gripper controls are physically executed with deterministic replay."""
import json
import threading
from http.client import HTTPConnection
import pytest
from systema.i_integration.server import ObserverServer


def call(port,method,path,payload=None):
    conn=HTTPConnection('127.0.0.1',port,timeout=90)
    body=None if payload is None else json.dumps(payload).encode()
    conn.request(method,path,body=body,
                 headers={'Content-Type':'application/json'} if body else {})
    r=conn.getresponse()
    status=r.status
    content=r.read()
    conn.close()
    try:return status,json.loads(content)
    except (ValueError,UnicodeDecodeError):return status,content


@pytest.fixture
def interactive():
    obj=ObserverServer(port=0,scene='living-gripper')
    thread=threading.Thread(target=obj.serve,daemon=True)
    thread.start()
    try:yield obj.http.server_address[1]
    finally:
        obj.close()
        thread.join(timeout=2)


def test_http_grip_motor_release_and_replay(interactive):
    p=interactive
    status,view=call(p,'GET','/api/state')
    assert status==200 and view['scene']=='living-gripper'
    assert view['grasps']==[]
    original_water=view['budgets']
    status,receipt=call(p,'POST','/api/grip',
                        {'actor_id':'actor_body','command':'close'})
    assert status==200 and receipt['index']==0
    assert len(call(p,'GET','/api/state')[1]['grasps'])==1
    assert call(p,'POST','/api/local-force',
                {'id':'actor_body','force_n_local':[0,60,0]})[0]==200
    assert call(p,'POST','/api/step',{'seconds':.04})[0]==200
    updated=call(p,'GET','/api/state')[1]
    assert updated['time_s']==pytest.approx(.04)
    assert updated['budgets']==pytest.approx(original_water,abs=1e-8)
    assert len(updated['grasps'])==1
    assert call(p,'POST','/api/grip',
                {'actor_id':'actor_body','command':'open'})[0]==200
    assert call(p,'GET','/api/state')[1]['grasps']==[]
    status,verified=call(p,'POST','/api/replay',{})
    assert status==200 and verified['ok'] and verified['steps']==4
    history=call(p,'GET','/api/history')[1]
    assert len(history['entries'])==4
    assert history['current_hash']==verified['final_hash']


def test_invalid_command_preserves_checkpoint_state(interactive):
    p=interactive
    initial=call(p,'GET','/api/history')[1]['current_hash']
    assert call(p,'POST','/api/grip',{'actor_id':'missing','command':'close'})[0]==400
    assert call(p,'POST','/api/local-force',
                {'id':'actor_body','force_n_local':[float('inf'),0,0]})[0]==400
    after=call(p,'GET','/api/history')[1]
    assert after['entries']==[]
    assert after['current_hash']==initial


def test_snapshot_restore_retains_physical_grasp(interactive):
    p=interactive
    assert call(p,'POST','/api/grip',
                {'actor_id':'actor_body','command':'close'})[0]==200
    assert call(p,'POST','/api/checkpoint',{})[0]==200
    assert call(p,'POST','/api/grip',
                {'actor_id':'actor_body','command':'open'})[0]==200
    assert not call(p,'GET','/api/state')[1]['grasps']
    assert call(p,'POST','/api/restore',{})[0]==200
    assert len(call(p,'GET','/api/state')[1]['grasps'])==1
