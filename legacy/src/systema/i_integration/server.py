"""Local-only observer/debug server. NOT System C API: observer has privileged
state access for development. Keep bound to 127.0.0.1 unless adding auth/TLS.
"""
from __future__ import annotations
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from io import BytesIO
from PIL import Image
import json,threading,traceback,copy,math
import numpy as np
from systema.i_integration.prototype import create_living_prototype,prototype_camera,prototype_state
from systema.connections.coupling import CoupledSimulator
from systema.i_integration.prototype_timeline import PrototypeTimeline
from systema.i_integration.demos.living_gripper_demo import make_living_gripper_world
from systema.i_integration.demos.nature_showcase import create_nature_showcase
from systema.i_integration.scene import create_demo
from systema.o_optics.optics import Camera
from systema.vec import v3
from systema.i_integration.observer_scene import observer_scene
from systema.i_integration.explorer import ensure_explorer
from systema.i_integration.observer_page import PAGE as OBSERVER_PAGE

UI=OBSERVER_PAGE

class ObserverServer:
    def __init__(self,host='127.0.0.1',port=8765,scene='nature'):
        if scene not in ('reference','living','living-gripper','nature'):
            raise ValueError('observer scene must be reference, living, nature or living-gripper')
        # Debugging endpoint intentionally listens ONLY on local loopback.
        if host not in ('127.0.0.1','localhost','::1'):
            raise ValueError('observer requires loopback binding, not a public network address')
        self.scene=scene
        self.sim=(create_living_prototype() if scene=='living' else
                  create_nature_showcase() if scene=='nature' else
                  make_living_gripper_world() if scene=='living-gripper' else create_demo())
        if scene=='nature':
            ensure_explorer(self.sim)
        self.cam=(prototype_camera(self.sim,width=240,height=160)
                  if scene in ('living','living-gripper','nature') else
                  Camera((64,59,3.2),(64.2,64.5,.65),width=320,height=220))
        self.initial=copy.deepcopy(self.sim.to_dict())
        self.timeline=(PrototypeTimeline(self.sim) if scene in ('living','living-gripper','nature') else None)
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
                                                 terrain=w.terrain,geometry=w.geometry,
                                                 surfaces=w.deformable_surfaces())
                            buf=BytesIO();Image.fromarray(raw).save(buf,'PNG')
                        return self.response(200,buf.getvalue(),'image/png')
                    if self.path in ('/api/scene3d','/api/scene3d?dynamic=1'):
                        dynamic=self.path.endswith('?dynamic=1')
                        with outer.lock:
                            frame=observer_scene(outer.sim,
                                grid_size=49 if outer.scene=='nature' else 41,
                                extent_m=58. if outer.scene=='nature' else 14.,
                                showcase=(outer.scene=='nature'),
                                include_terrain=not dynamic)
                        return self.response(200,json.dumps(frame,allow_nan=False).encode())
                    if self.path=='/api/state':
                        with outer.lock:
                            x=outer.sim
                            report=(prototype_state(x) if outer.scene in ('living','living-gripper','nature')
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
                        if self.path=='/api/tick':
                            if outer.timeline is None:
                                raise ValueError('continuous playback requires living World')
                            if set(data)!={'seconds'}:
                                raise ValueError('tick accepts only simulation seconds')
                            seconds=float(data['seconds'])
                            if not math.isfinite(seconds) or not 1e-5<=seconds<=1.0:
                                raise ValueError('tick seconds must be in (0, 1]')
                            # Bounded recent replay window: compact only at a
                            # checkpoint boundary, never silently lose state.
                            if len(outer.timeline.history)>=min(120,outer.timeline.max_actions-1):
                                outer.timeline=PrototypeTimeline(outer.sim,max_actions=outer.timeline.max_actions)
                            receipt=outer.timeline.apply('step',{'seconds':seconds})
                            outer.sim=outer.timeline.sim
                            return self.response(200,json.dumps({'time_s':outer.sim.world.time,
                                'window_actions':len(outer.timeline.history)}).encode())
                        if outer.timeline is not None and self.path in (
                            '/api/step','/api/force','/api/engrave',
                            '/api/goal','/api/sound','/api/grip',
                            '/api/local-force','/api/drive','/api/interact'):
                            # Keyboard movement can be the only continuous
                            # input for minutes. Compact its replay window at
                            # an exact World checkpoint, as /api/tick does.
                            if len(outer.timeline.history)>=min(
                                120,outer.timeline.max_actions-1):
                                outer.timeline=PrototypeTimeline(
                                    outer.sim,max_actions=outer.timeline.max_actions)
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
                            if outer.scene in ('living','living-gripper','nature'):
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
                            if outer.scene not in ('living','living-gripper','nature'):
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
                            from systema.i_integration.demos.tool_work_prototype import workpiece_face_point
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
