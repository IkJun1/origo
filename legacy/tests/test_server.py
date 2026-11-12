from urllib.request import urlopen,Request
import json,threading
from systema.i_integration.server import ObserverServer

def test_local_observer_http_smoke():
    s=ObserverServer(port=0)
    t=threading.Thread(target=s.serve,daemon=True)
    t.start();port=s.http.server_address[1]
    try:
        with urlopen(f'http://127.0.0.1:{port}/') as r:
            assert r.status==200 and b'System A' in r.read()
        with urlopen(f'http://127.0.0.1:{port}/api/camera') as r:
            assert r.read(8)==b'\x89PNG\r\n\x1a\n'
        request=Request(f'http://127.0.0.1:{port}/api/step',json.dumps({'seconds':.05}).encode(),{'Content-Type':'application/json'},method='POST')
        with urlopen(request) as r:assert r.status==200
        with urlopen(f'http://127.0.0.1:{port}/api/state') as r:state=json.load(r)
        assert state['time_s']>.04
    finally:s.close();t.join(timeout=2)
