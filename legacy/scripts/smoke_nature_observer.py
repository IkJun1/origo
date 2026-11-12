#!/usr/bin/env python3
"""Check that a real local 3D scene is drawn from World and time is not fake."""
import json
import threading
from http.client import HTTPConnection
from systema.i_integration.server import ObserverServer

s=ObserverServer(port=0,scene='living')
t=threading.Thread(target=s.serve,daemon=True)
t.start()

def query(method,path,payload=None):
    c=HTTPConnection('127.0.0.1',s.http.server_address[1],timeout=60)
    data=None if payload is None else json.dumps(payload).encode()
    c.request(method,path,body=data,headers={'Content-Type':'application/json'}
              if payload is not None else {})
    r=c.getresponse()
    code=r.status;raw=r.read();c.close()
    assert code==200,(path,code,raw[:200])
    return json.loads(raw)

try:
    original=query('GET','/api/scene3d')
    assert original['terrain']['heights_m'] and original['water']
    assert len(original['plants'])>=2 and len(original['animals'])>=1
    assert any('mesh' in b for b in original['bodies'])
    assert original['time_s']==0.
    updated=query('POST','/api/tick',{'seconds':.1})
    assert abs(updated['time_s']-.1)<1e-10
    frame=query('GET','/api/scene3d')
    assert abs(frame['time_s']-.1)<1e-10
    assert query('GET','/api/scene3d')['time_s']==frame['time_s']
    print(json.dumps(dict(entities=len(frame['bodies']),
                          plants=len(frame['plants']),animals=len(frame['animals']),
                          integrated_time_s=frame['time_s'],passed=True),indent=2))
finally:
    s.close()
    t.join(timeout=2)
