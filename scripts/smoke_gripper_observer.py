#!/usr/bin/env python3
"""Real HTTP observer endpoint operates physical gripper and replays actions."""
import json
import threading
from http.client import HTTPConnection
from systema.i_integration.server import ObserverServer


def req(port,method,path,payload=None):
    c=HTTPConnection('127.0.0.1',port,timeout=90)
    data=None if payload is None else json.dumps(payload).encode()
    c.request(method,path,body=data,headers={'Content-Type':'application/json'}
              if data else {})
    r=c.getresponse()
    raw=r.read()
    code=r.status
    c.close()
    assert code==200,(path,code,raw[:300])
    return json.loads(raw)


server=ObserverServer(port=0,scene='living-gripper')
thread=threading.Thread(target=server.serve,daemon=True)
thread.start()
try:
    port=server.http.server_address[1]
    req(port,'POST','/api/grip',{'actor_id':'actor_body','command':'close'})
    req(port,'POST','/api/local-force',{'id':'actor_body','force_n_local':[0,60,0]})
    req(port,'POST','/api/step',{'seconds':.04})
    state=req(port,'GET','/api/state')
    assert len(state['grasps'])==1
    verification=req(port,'POST','/api/replay',{})
    assert verification['ok'] and verification['steps']==3
    print(json.dumps(dict(world_time_s=state['time_s'],
                          active_grasps=len(state['grasps']),
                          replay_actions=verification['steps'],
                          passed=True),indent=2))
finally:
    server.close()
    thread.join(timeout=2)
