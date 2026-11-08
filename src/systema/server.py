"""Local-only observer/debug server. NOT System C API: observer has privileged
state access for development. Keep bound to 127.0.0.1 unless adding auth/TLS.
"""
from __future__ import annotations
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from io import BytesIO
from PIL import Image
import json,threading,traceback,copy,math
import numpy as np
from .prototype import create_living_prototype,prototype_camera,prototype_state
from .coupling import CoupledSimulator
from .prototype_timeline import PrototypeTimeline
from .living_gripper_demo import make_living_gripper_world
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
<main><section class="panel"><h2>가상 카메라 (RGB 센서)</h2><img id="image" alt="시각 센서 이미지" src="/api/camera"/><p class="note">실제 World 지형과 점유 복셀을 함께 관찰합니다. 물체·생태계·내부 장부는 관찰자에게만 표시되며 AI 에이전트에게는 제공되지 않습니다.</p></section>
<section class="panel"><h2>물리 실험</h2>
<button onclick="post('/api/step',{seconds:.2})">물리 0.2초</button>
<button onclick="post('/api/step',{seconds:2})">물리 2초</button>
<button onclick="post('/api/force',{id:'stone',force:[0,120,120]})">돌에 힘 가하기</button>
<button onclick="post('/api/engrave',{id:'wood',energy_j:100000000,tool:'flint'})">목재 표면 가공</button>
<button onclick="post('/api/sound',{frequency:440})">소리 발생</button>
<h3>생태계 조작 (living 장면)</h3>
<button onclick="post('/api/goal',{animal_id:'deer_1',target_xy:[65.5,62.5]})">사슴을 풀 근처로 이동</button>
<button onclick="post('/api/goal',{animal_id:'deer_1',target_xy:[68,67]})">사슴을 언덕으로 이동</button>
<button onclick="post('/api/engrave',{id:'log',energy_j:100000000,tool:'flint'})">통나무 가공</button>
<h3>물리적 그리퍼 조작 (living-gripper 장면)</h3>
<button onclick="post('/api/grip',{actor_id:'actor_body',command:'close'})">몸 앞의 물체 잡기</button>
<button onclick="post('/api/local-force',{id:'actor_body',force_n_local:[0,80,0]})">몸 앞으로 힘 주기</button>
<button onclick="post('/api/grip',{actor_id:'actor_body',command:'open'})">물체 놓기</button>
<h3>실험 재현</h3>
<button onclick="post('/api/checkpoint',{})">현재 상태 저장</button>
<button onclick="post('/api/restore',{})">저장 지점 복원</button>
<button onclick="post('/api/reset',{})">장면 처음으로</button>
<button onclick="post('/api/replay',{})">행동 이력 재현 검증</button>
<p class="note" id="mode-note">실행 예: uv run python -m systema serve --scene living</p>
<h3>간이 지형 지도</h3><canvas id="map" width="256" height="256" style="max-width:100%;border:1px solid #36504b"></canvas>
<h3>세계 상태 (관찰자 전용)</h3><pre id="state">loading</pre>
<p class="note">관찰자용 디버그 인터페이스에는 물체 ID와 내부 상태가 있습니다. System C의 입력은 별도 BodyPort에서 RGB·음압·접촉 신호로 제한됩니다.</p>
</section></main>
<script>
async function refresh(){
const s=await fetch('/api/state').then(r=>r.json());
document.getElementById('mode-note').textContent='현재 장면: '+s.scene+' · 시뮬레이션 시간: '+Number(s.time_s).toFixed(2)+'초';
document.getElementById('state').textContent=JSON.stringify(s,null,2);
document.getElementById('image').src='/api/camera?ts='+Date.now();
const m=await fetch('/api/map').then(r=>r.json());
const cv=document.getElementById('map'),ctx=cv.getContext('2d');
const width=m.heights[0].length,height=m.heights.length;
const pixels=cv.width/width;
const flattened=m.heights.flat(),min=Math.min(...flattened),max=Math.max(...flattened);
for(let i=0;i<height;i++)for(let j=0;j<width;j++){
const v=(m.heights[i][j]-min)/Math.max(max-min,.001);
ctx.fillStyle='rgb('+Math.round(24+62*v)+','+Math.round(75+100*v)+','+Math.round(69+36*v)+')';
ctx.fillRect(j*pixels,i*pixels,pixels+1,pixels+1);
}
for(const p of m.bodies){const x=(p.x-m.origin[0])/m.pitch*pixels;
const y=(p.y-m.origin[1])/m.pitch*pixels;
ctx.fillStyle=p.kind==='animal'?'#ffcc67':p.kind==='plant'?'#88f098':'#f7e4df';
ctx.beginPath();ctx.arc(x,y,Math.max(2,pixels*.25),0,Math.PI*2);ctx.fill();}
}
async function post(url,payload){
const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
if(!r.ok){alert(await r.text());return;}
await refresh();
}
refresh()
</script></body></html>'''

class ObserverServer:
    def __init__(self,host='127.0.0.1',port=8765,scene='reference'):
        if scene not in ('reference','living','living-gripper'):
            raise ValueError('observer scene must be reference, living or living-gripper')
        # Debugging endpoint intentionally listens ONLY on local loopback.
        if host not in ('127.0.0.1','localhost','::1'):
            raise ValueError('observer requires loopback binding, not a public network address')
        self.scene=scene
        self.sim=(create_living_prototype() if scene=='living' else
                  make_living_gripper_world() if scene=='living-gripper' else create_demo())
        self.cam=(prototype_camera(self.sim,width=240,height=160)
                  if scene in ('living','living-gripper') else
                  Camera((64,59,3.2),(64.2,64.5,.65),width=320,height=220))
        self.initial=copy.deepcopy(self.sim.to_dict())
        self.timeline=(PrototypeTimeline(self.sim) if scene in ('living','living-gripper') else None)
        self.checkpoint=None
        self.lock=threading.RLock()
        outer=self
        class Handler(BaseHTTPRequestHandler):
            def response(self,code,payload,content_type='application/json'):
                self.send_response(code);self.send_header('Content-Type',content_type)
                self.send_header('Cache-Control','no-store')
                self.send_header('X-Content-Type-Options','nosniff')
                self.send_header('Content-Length',str(len(payload)))
                self.end_headers();self.wfile.write(payload)
            def do_GET(self):
                try:
                    if self.path.startswith('/api/camera'):
                        with outer.lock:
                            w=outer.sim.world
                            raw=outer.cam.render(w.mechanics.bodies.values(),
                                                 w.mechanics.ground_z,
                                                 terrain=w.terrain,geometry=w.geometry)
                            buf=BytesIO();Image.fromarray(raw).save(buf,'PNG')
                        return self.response(200,buf.getvalue(),'image/png')
                    if self.path=='/api/state':
                        with outer.lock:
                            x=outer.sim
                            report=(prototype_state(x) if outer.scene in ('living','living-gripper')
                                else dict(time_s=x.world.time,bodies=[
                                    dict(id=b.id,position=[round(v,4) for v in b.position],
                                    mass_kg=round(b.mass,5),
                                    temperature_k=round(b.temperature,2),
                                    material=b.material)
                                    for b in x.world.mechanics.bodies.values()],
                                    diagnostics=dict(vars(x.diagnostics)),
                                    water_volume_m3=x.water.volume_m3 if x.water else None,
                                    chemistry={k:v.moles for k,v in x.world.mixture.items()}))
                            report['scene']=outer.scene
                            report['has_checkpoint']=outer.checkpoint is not None
                            if outer.timeline is not None:
                                report['replay_actions']=len(outer.timeline.history)
                                report['last_action_failure']=outer.timeline.last_failure
                        return self.response(200,json.dumps(report,allow_nan=False).encode())
                    if self.path=='/api/history':
                        if outer.timeline is None:
                            return self.response(400,b'no living scene','text/plain')
                        with outer.lock:
                            record=outer.timeline.export()
                        return self.response(200,json.dumps(record,allow_nan=False).encode())
                    if self.path=='/api/map':
                        with outer.lock:
                            w=outer.sim.world
                            pitch=1.
                            grid=np.arange(16,dtype=float)
                            ox,oy=56.,56.
                            xx,yy=np.meshgrid(ox+(grid+.5)*pitch,oy+(grid+.5)*pitch)
                            height=(w.terrain.height_many(xx,yy) if w.terrain is not None
                                    else np.full(xx.shape,w.mechanics.ground_z))
                            markers=[]
                            for b in w.mechanics.bodies.values():
                                markers.append(dict(x=float(b.position[0]),
                                    y=float(b.position[1]),
                                    kind=('animal' if b.id.startswith('animal:') else
                                          'plant' if b.id.startswith('plant:') else 'object')))
                            response=dict(origin=[ox,oy],pitch=pitch,heights=height.tolist(),
                                          bodies=markers)
                        return self.response(200,json.dumps(response).encode())
                    if self.path=='/':return self.response(200,UI.encode('utf-8'),'text/html; charset=utf-8')
                    return self.response(404,b'not found','text/plain')
                except Exception as e:return self.response(500,str(e).encode(),'text/plain')
            def do_POST(self):
                try:
                    length=int(self.headers.get('Content-Length','0'))
                    if not 0<length<=4096:raise ValueError('invalid request size')
                    data=json.loads(self.rfile.read(length))
                    if not isinstance(data,dict):raise ValueError('JSON object required')
                    with outer.lock:
                        if outer.timeline is not None and self.path in (
                            '/api/step','/api/force','/api/engrave',
                            '/api/goal','/api/sound','/api/grip',
                            '/api/local-force'):
                            action=self.path.removeprefix('/api/')
                            receipt=outer.timeline.apply(action,data)
                            outer.sim=outer.timeline.sim
                            return self.response(200,json.dumps(receipt).encode())
                        if self.path=='/api/replay':
                            if outer.timeline is None:
                                raise ValueError('action replay requires living scene')
                            receipt=outer.timeline.replay()
                            return self.response(200,json.dumps(receipt).encode())
                        if self.path=='/api/step':
                            sec=float(data['seconds'])
                            if not math.isfinite(sec) or not .00001<=sec<=2:
                                raise ValueError('step seconds must be within (0, 2]')
                            if outer.scene in ('living','living-gripper'):
                                # All changes commit only after a completely
                                # successful water/carbon/physics candidate.
                                outer.sim=outer.sim.transactional_advance(
                                    sec,dt=min(.05,sec),max_steps=100,trace_entries=96)
                            else:
                                outer.sim.advance(sec)
                        elif self.path=='/api/checkpoint':
                            outer.checkpoint=copy.deepcopy(outer.sim.to_dict())
                        elif self.path=='/api/restore':
                            if outer.checkpoint is None:
                                raise ValueError('no in-memory checkpoint has been saved')
                            outer.sim=CoupledSimulator.from_dict(copy.deepcopy(outer.checkpoint))
                            if outer.timeline is not None:
                                outer.timeline=PrototypeTimeline(outer.sim)
                        elif self.path=='/api/reset':
                            outer.sim=CoupledSimulator.from_dict(copy.deepcopy(outer.initial))
                            if outer.timeline is not None:
                                outer.timeline=PrototypeTimeline(outer.sim)
                        elif self.path=='/api/goal':
                            if outer.scene not in ('living','living-gripper'):
                                raise ValueError('goal requires living scene')
                            outer.sim.set_physical_animal_goal(data['animal_id'],data['target_xy'])
                        elif self.path=='/api/force':
                            b=outer.sim.world.mechanics.bodies[data['id']]
                            if b.static:raise ValueError('cannot move a fixed body')
                            force=data['force']
                            if len(force)!=3:raise ValueError('force must be a 3-vector')
                            v=np.asarray(force,dtype=float)
                            if not np.isfinite(v).all() or np.linalg.norm(v)>50000:raise ValueError('invalid force')
                            b.force+=v
                        elif self.path=='/api/engrave':
                            object_id=data['id']
                            if object_id not in outer.sim.world.geometry:
                                raise ValueError('unknown editable voxel object')
                            work=float(data['energy_j'])
                            if not math.isfinite(work) or not 0<work<=1e8:
                                raise ValueError('invalid finite work budget')
                            solid=outer.sim.world.geometry[object_id]
                            # Choose the exact local +Y occupied surface rather
                            # than inventing a contact point outside the solid.
                            bounds=solid.positions()
                            from .tool_work_prototype import workpiece_face_point
                            center=workpiece_face_point(solid)
                            outer.sim.world.engrave(object_id,center,.095,work,
                                                    data.get('tool','flint'))
                        elif self.path=='/api/sound':
                            frequency=float(data.get('frequency',440))
                            if not math.isfinite(frequency) or not 20<=frequency<=20000:
                                raise ValueError('invalid sound frequency')
                            outer.sim.world.emit([64,64,1],frequency,.1,.3)
                        else:return self.response(404,b'not found','text/plain')
                    return self.response(200,b'{"ok":true}')
                except (KeyError,ValueError,TypeError,RuntimeError) as e:
                    return self.response(400,str(e).encode(),'text/plain')
                except Exception as e:return self.response(500,str(e).encode(),'text/plain')
            def log_message(self,fmt,*args):pass
        self.http=ThreadingHTTPServer((host,port),Handler)
    def serve(self):
        print(f'System A observer: http://{self.http.server_address[0]}:{self.http.server_address[1]}',flush=True)
        self.http.serve_forever()
    def close(self):self.http.shutdown();self.http.server_close()
