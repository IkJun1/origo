"""Local-only observer/debug server. NOT System C API: observer has privileged
state access for development. Keep bound to 127.0.0.1 unless adding auth/TLS.
"""
from __future__ import annotations
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from io import BytesIO
from PIL import Image
import json,threading,traceback
from .scene import create_demo
from .optics import Camera
from .vec import v3

UI=r'''<!doctype html><html lang="ko"><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>System A — Observer</title><style>
:root{font-family:system-ui,'Noto Sans KR',sans-serif;color-scheme:dark}*{box-sizing:border-box}
body{margin:0;background:#10171a;color:#e3efed}header{padding:20px 25px;background:#192428;border-bottom:1px solid #36504b}h1{font-size:19px;margin:0}small{color:#b1c4be}
main{display:grid;grid-template-columns:minmax(300px,2fr) minmax(260px,1fr);gap:20px;max-width:1250px;margin:22px auto;padding:0 16px}
.panel{background:#192427;border:1px solid #35504a;border-radius:12px;padding:16px}img{width:100%;image-rendering:pixelated;border-radius:6px;background:#8fb8dc}
button{border:1px solid #4c7b70;background:#26594f;color:white;border-radius:8px;padding:10px 12px;cursor:pointer;margin:4px 3px 4px 0}
button:hover{background:#397265}pre{overflow:auto;background:#122023;padding:12px;border-radius:8px;font-size:12px;max-height:380px}p{line-height:1.55} .note{color:#c1d1cb;font-size:13px}
@media(max-width:750px){main{grid-template-columns:1fr}}
</style></head><body><header><h1>Human Simulation · System A / Observer</h1><small>CPU 레퍼런스 · 물리 인과성 검증용, 고정밀 엔지니어링 솔버 아님</small></header>
<main><section class="panel"><h2>가상 카메라 (RGB 센서)</h2><img id="image" alt="시각 센서 이미지" src="/api/camera"/><p class="note">이 화면은 3D 구형 충돌 형상에 대한 경량 광선 캐스팅입니다. 별도 생성된 GLB의 생태계 장면은 독립적인 관찰 시각화이며 센서와 완전히 동기화되지 않았습니다.</p></section>
<section class="panel"><h2>물리 실험</h2>
<button onclick="post('/api/step',{seconds:.2})">물리 0.2초</button>
<button onclick="post('/api/step',{seconds:2})">물리 2초</button>
<button onclick="post('/api/force',{id:'stone',force:[0,120,120]})">돌에 힘 가하기</button>
<button onclick="post('/api/engrave',{id:'wood',energy_j:1000000,tool:'flint'})">목재 표면 가공</button>
<button onclick="post('/api/sound',{frequency:440})">소리 발생</button>
<h3>세계 상태 (관찰자 전용)</h3><pre id="state">loading</pre>
<p class="note">관찰자용 디버그 인터페이스에는 물체 ID와 내부 상태가 있습니다. System C의 입력은 별도 BodyPort에서 RGB·음압·접촉 신호로 제한됩니다.</p>
</section></main>
<script>
async function refresh(){let s=await fetch('/api/state').then(r=>r.json());document.getElementById('state').textContent=JSON.stringify(s,null,2);document.getElementById('image').src='/api/camera?ts='+Date.now()}
async function post(url,payload){let r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});if(!r.ok)alert(await r.text());refresh()}
refresh()
</script></body></html>'''

class ObserverServer:
    def __init__(self,host='127.0.0.1',port=8765):
        self.sim=create_demo()
        self.cam=Camera((64,59,3.2),(64.2,64.5,.65),width=320,height=220)
        self.lock=threading.RLock()
        outer=self
        class Handler(BaseHTTPRequestHandler):
            def response(self,code,payload,content_type='application/json'):
                self.send_response(code);self.send_header('Content-Type',content_type)
                self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(payload)))
                self.end_headers();self.wfile.write(payload)
            def do_GET(self):
                try:
                    if self.path.startswith('/api/camera'):
                        with outer.lock:
                            raw=outer.cam.render(outer.sim.world.mechanics.bodies.values())
                            buf=BytesIO();Image.fromarray(raw).save(buf,'PNG')
                        return self.response(200,buf.getvalue(),'image/png')
                    if self.path=='/api/state':
                        with outer.lock:
                            x=outer.sim
                            report=dict(time_s=x.world.time,bodies=[dict(id=b.id,position=[round(v,4) for v in b.position],mass_kg=round(b.mass,5),temperature_k=round(b.temperature,2),material=b.material) for b in x.world.mechanics.bodies.values()],
                                        diagnostics=vars(x.diagnostics),water_volume_m3=x.water.volume_m3 if x.water else None,
                                        chemistry={k:v.moles for k,v in x.world.mixture.items()})
                        return self.response(200,json.dumps(report).encode())
                    if self.path=='/':return self.response(200,UI.encode('utf-8'),'text/html; charset=utf-8')
                    return self.response(404,b'not found','text/plain')
                except Exception as e:return self.response(500,str(e).encode(),'text/plain')
            def do_POST(self):
                try:
                    length=int(self.headers.get('Content-Length','0'))
                    if length>4096:raise ValueError('request too large')
                    data=json.loads(self.rfile.read(length))
                    with outer.lock:
                        if self.path=='/api/step':
                            sec=float(data['seconds'])
                            if not .00001<=sec<=5:raise ValueError('step seconds must be 0..5')
                            outer.sim.advance(sec)
                        elif self.path=='/api/force':
                            b=outer.sim.world.mechanics.bodies[data['id']]
                            if b.static:raise ValueError('cannot move a fixed body')
                            force=data['force']
                            if len(force)!=3:raise ValueError('force must be a 3-vector')
                            from .vec import v3
                            import numpy as np
                            v=np.asarray(force,dtype=float)
                            if not np.isfinite(v).all() or np.linalg.norm(v)>50000:raise ValueError('invalid force')
                            b.force+=v
                        elif self.path=='/api/engrave':
                            outer.sim.world.engrave(data['id'],[0,.225,0],.04,float(data['energy_j']),data.get('tool','flint'))
                        elif self.path=='/api/sound':
                            outer.sim.world.emit([64,64,1],float(data.get('frequency',440)),.1,.3)
                        else:return self.response(404,b'not found','text/plain')
                    return self.response(200,b'{"ok":true}')
                except (KeyError,ValueError,TypeError) as e:return self.response(400,str(e).encode(),'text/plain')
                except Exception as e:return self.response(500,str(e).encode(),'text/plain')
            def log_message(self,fmt,*args):pass
        self.http=ThreadingHTTPServer((host,port),Handler)
    def serve(self):
        print(f'System A observer: http://{self.http.server_address[0]}:{self.http.server_address[1]}',flush=True)
        self.http.serve_forever()
    def close(self):self.http.shutdown();self.http.server_close()
