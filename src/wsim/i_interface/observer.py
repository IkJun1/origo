"""관찰자 프로세스(I03, ARCHITECTURE 4.1절): 자유 시점 ↔ 캐릭터 시점, 재생·정지·배속, 저장·복원, 힘으로 찌르기.
정답(몸체 칸)을 볼 수 있는 특권 뷰다. 상태는 바꾸지 않고 명령만 물리 프로세스로 보낸다. 렌더와 같은 공유 메모리 자세를 읽는다.
키: space 정지/재생, n 빠르게, b 느리게, c 다음 개체 시점, v 자유 시점, g 앞의 물체를 찌름, k 저장, l 복원.
stream=(host, port): 창 없이(offscreen) 그린 화면을 브라우저로 보낸다(MJPEG). 브라우저 키는 같은 명령 길을 타고, w a s d r f와 화살표가 자유 시점을 움직인다."""
import time
import numpy as np
from ..o_optics.bus import Bus, WRITTEN, STOP, OBS_READY, OBS_FRAMES, OBS_GPU
from ..o_optics.scene import RenderScene
from . import body_spec as bs

POKE_N_S = 2.0        # 찌르기 충격량 상한(N·s): 손 힘 상한 300 N × 제어 틱 10 ms의 약 0.7배


def eye_pose(P, s):
    return P[s, :3] + [0, 0, bs.EYE_Z - bs.TORSO['z']], P[s, 3:7]


def pick(P, active, cam_p, cam_q, max_d=10.0):
    """시점 앞 방향에 가장 가까운 깨어 있는 칸(특권: 정답 칸 번호를 쓴다)."""
    w, x, y, z = cam_q; f = np.array([1 - 2 * (y * y + z * z), 2 * (x * y + w * z), 2 * (x * z - w * y)])
    idx = np.nonzero(active)[0]
    if not len(idx): return None
    d = P[idx, :3] - cam_p; t = d @ f; perp = np.linalg.norm(d - t[:, None] * f, axis=1)
    ok = (t > 0) & (t < max_d)
    if not ok.any(): return None
    i = idx[ok][np.argmin(perp[ok] + 0.05 * t[ok])]
    return int(i), f


PAGE = '''<!doctype html><meta charset=utf-8><title>wsim observer</title>
<style>body{margin:0;background:#111;color:#ddd;font:14px sans-serif}img{width:100%;max-width:960px;display:block}p{margin:8px}</style>
<img src=/stream><p>space 정지/재생 &middot; n/b 빠르게/느리게 &middot; c 개체 시점 &middot; v 자유 시점 &middot; w a s d 이동 &middot; r f 위아래 &middot; 화살표 돌기 &middot; g 찌르기 &middot; k 저장 &middot; l 복원</p>
<script>document.onkeydown=e=>{let k=e.key==' '?'space':e.key;fetch('/key?k='+encodeURIComponent(k));if(k=='space'||k.startsWith('Arrow'))e.preventDefault()}</script>'''.encode()


def serve(host, port, latest, web_keys):
    """브라우저 보기: / 페이지, /stream MJPEG, /key?k= 키 입력(관찰자 명령 길로)."""
    import threading, urllib.parse
    from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            if u.path == '/key':
                k = urllib.parse.parse_qs(u.query).get('k', [''])[0][:16]; web_keys.append(k); self.send_response(204); self.end_headers(); return
            if u.path == '/stream':
                self.send_response(200); self.send_header('Content-Type', 'multipart/x-mixed-replace; boundary=f'); self.end_headers(); n = -1
                try:
                    while True:
                        if latest[0] is not None and latest[1] != n:
                            n = latest[1]; jpg = latest[0]
                            self.wfile.write(b'--f\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n' % len(jpg) + jpg + b'\r\n')
                        time.sleep(0.01)
                except (BrokenPipeError, ConnectionResetError): return
            self.send_response(200); self.send_header('Content-Type', 'text/html; charset=utf-8'); self.end_headers(); self.wfile.write(PAGE)

    srv = ThreadingHTTPServer((host, port), H); srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f'observer: http://{host}:{port}/', flush=True)


def fly(state, k, dt=1.0 / 30):
    """자유 시점(브라우저): state = [x, y, z, yaw, pitch]. 이동 2 m/s 대신 키 한 번에 0.25 m, 돌기 5°."""
    x, y, z, yaw, pitch = state; f = np.array([np.cos(yaw), np.sin(yaw), 0.0]); l = np.array([-np.sin(yaw), np.cos(yaw), 0.0]); s = 0.25
    d = {'w': s * f, 's': -s * f, 'a': s * l, 'd': -s * l, 'r': [0, 0, s], 'f': [0, 0, -s]}.get(k)
    if d is not None: x, y, z = np.array([x, y, z]) + d
    yaw += {'ArrowLeft': 0.087, 'ArrowRight': -0.087}.get(k, 0.0); pitch = float(np.clip(pitch + {'ArrowUp': -0.087, 'ArrowDown': 0.087}.get(k, 0.0), -1.5, 1.5))
    return [float(x), float(y), float(z), yaw, pitch]


def fly_quat(yaw, pitch):
    """yaw(z 둘레) 다음 pitch(+ 아래, y 둘레). SAPIEN 카메라는 +x를 본다."""
    cy, sy, cp, sp = np.cos(yaw / 2), np.sin(yaw / 2), np.cos(pitch / 2), np.sin(pitch / 2)
    return [cy * cp, -sy * sp, cy * sp, sy * cp]


def main(bus_args, conn, mode='window', size=(960, 540), fps=30.0, script=None, shot=None, stream=None, cam0=None):
    """script: 시험용 키 입력 열[(프레임, 키)]. 창 없이도 같은 명령 길을 탄다. shot: (프레임, png 경로) 화면 저장.
    cam0: 첫 자유 시점 [x, y, z, yaw, pitch](없으면 원점 작업대를 비스듬히 내려다본다)."""
    import sapien
    bus = Bus(*bus_args[:3], name=bus_args[3])
    pkg = conn.recv(); rs = RenderScene(pkg, bus.n_slots); torso = pkg['torso_slots']
    viewer = cam = None
    if mode == 'window':
        from sapien.utils import Viewer
        viewer = Viewer(resolutions=size); viewer.set_scene(rs.scene); viewer.set_camera_xyz(-8, 0, 4); viewer.set_camera_rpy(0, -0.35, 0)
        if cam0 is not None: viewer.set_camera_pose(sapien.Pose(cam0[:3], fly_quat(*cam0[3:])))
    else:
        cam = rs.scene.add_camera('observer', size[0], size[1], 1.0, 0.05, 300.0); cam.set_local_pose(sapien.Pose([-8, 0, 4], [0.985, 0, 0.174, 0]))
    bus.ctr[OBS_READY] = 1
    view, paused, speed, frame = -1, False, 1.0, 0
    keys = dict(script or [])
    last = None
    latest, web_keys, cam_state, now = [None, 0], [], list(cam0) if cam0 is not None else [-1.6, -1.2, 1.9, 0.46, 0.42], set()   # 브라우저 첫 시점
    if stream:
        serve(stream[0], int(stream[1]), latest, web_keys)
        if cam is not None: cam.set_local_pose(sapien.Pose(cam_state[:3], fly_quat(*cam_state[3:])))
    while not bus.ctr[STOP] and not (viewer is not None and viewer.closed):
        t0 = time.perf_counter()
        while conn.poll():
            m = conn.recv()
            if rs.apply(m): pass
            elif m[0] == 'reset':                                # 복원: 장면 전체를 다시 만든다
                pose = cam.get_local_pose() if cam is not None else None
                rs = RenderScene(m[1], bus.n_slots); torso = m[1]['torso_slots']; last = None
                if viewer is not None: viewer.set_scene(rs.scene)
                else: cam = rs.scene.add_camera('observer', size[0], size[1], 1.0, 0.05, 300.0); cam.set_local_pose(pose)
        P = bus.pose.copy(); A = bus.active.copy(); R = bus.rev.copy(); tick = int(bus.ctr[WRITTEN])
        if tick >= 0:
            try: rs.update(P, R, A, last is None or tick // 500 != last // 500)
            except RuntimeError: pass                          # 새 메시가 오는 중: 이 프레임은 앞 장면을 그린다
            last = tick
        now = set()
        while web_keys: now.add(web_keys.pop(0))
        pressed = lambda k: keys.get(frame) == k or k in now or (viewer is not None and viewer.window.key_press(k))
        if cam is not None and view < 0 and now & {'w', 'a', 's', 'd', 'r', 'f', 'ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'}:
            for k in now: cam_state = fly(cam_state, k)
            cam.set_local_pose(sapien.Pose(cam_state[:3], fly_quat(*cam_state[3:])))
        if pressed('space'): paused = not paused; conn.send(('pause', paused))
        if pressed('n'): speed = min(speed * 2, 64.0); conn.send(('speed', speed))
        if pressed('b'): speed = max(speed / 2, 0.125); conn.send(('speed', speed))
        if pressed('c'): view = (view + 1) % len(torso)
        if pressed('v'):
            view = -1
            if cam is not None and stream: cam.set_local_pose(sapien.Pose(cam_state[:3], fly_quat(*cam_state[3:])))
        if pressed('k'): conn.send(('save',))
        if pressed('l'): conn.send(('restore',))
        if view >= 0:
            p, q = eye_pose(P, torso[view])
            viewer.set_camera_pose(sapien.Pose(p, q)) if viewer is not None else cam.set_local_pose(sapien.Pose(p, q))
        if pressed('g'):
            cp = viewer.window.get_camera_pose() if viewer is not None else cam.get_local_pose()
            hit = pick(P, A, np.array(cp.p), np.array(cp.q))
            if hit: conn.send(('poke', hit[0], (POKE_N_S * hit[1]).tolist(), P[hit[0], :3].tolist()))
        if viewer is not None:
            rs.scene.update_render(); viewer.render()
        else:
            rs.scene.update_render(); cam.take_picture(); pic = cam.get_picture('Color')
            if stream:
                import cv2
                rgb = (np.clip(pic[..., :3], 0, 1) * 255).astype(np.uint8)
                latest[0] = cv2.imencode('.jpg', cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes(); latest[1] += 1
        if shot and frame == shot[0]:
            from PIL import Image
            pic = viewer.window.get_picture('Color') if viewer is not None else cam.get_picture('Color')
            Image.fromarray((np.clip(pic[..., :3], 0, 1) * 255).astype(np.uint8)).save(shot[1])
        frame += 1; bus.ctr[OBS_FRAMES] = frame
        if frame == 60:
            import os
            from ..o_optics.render import gpu_mib
            bus.ctr[OBS_GPU] = gpu_mib(os.getpid())
        dt = 1.0 / fps - (time.perf_counter() - t0)
        if dt > 0: time.sleep(dt)
    if viewer is not None: viewer.close()
    bus.close()
