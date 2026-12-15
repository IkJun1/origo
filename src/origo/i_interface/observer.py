"""관찰자 프로세스(I03, ARCHITECTURE 4.1절): 자유 시점 ↔ 캐릭터 시점, 재생·정지·배속, 저장·복원, 힘으로 찌르기.
정답(몸체 칸)을 볼 수 있는 특권 뷰다. 상태는 바꾸지 않고 명령만 물리 프로세스로 보낸다. 렌더와 같은 공유 메모리 자세를 읽는다.
키: space 정지/재생, . 한 걸음(0.1초), n 빠르게, b 느리게, t 개체 따라가기(3인칭), c 개체 눈 시점, v 자유 시점, 0 처음 시점,
g 앞(가운데 +)의 물체를 찌름, k 저장, l 복원.
tools(세계 보기, A121): 화면을 눌러 사람·동물·돌·나무를 땅에 놓고(놀이터, 물리 프로세스의 sandbox), 개체 하나를 조종한다(play: w s 앞뒤, a d 옆,
Shift 달리기, 끌기·← → 돌기, e 집기/놓기, z 쪼그리기, [ ] 고개 좌우). 조종 중 시점은 그 개체 뒤 3인칭이다.
stream=(host, port): 창 없이(offscreen) 그린 화면을 브라우저로 보낸다(MJPEG). 브라우저 키는 같은 명령 길을 타고, w a s d r f와 화살표는 누르는 동안
자유 시점을 움직이고(초당 3 m·60°, Shift면 이동 5배), 화면을 끌면 둘러본다. 자유 시점이 다른 청크로 가면 물리 프로세스에 알린다(개체 없는 세계는 상세 창이 따라온다, A97)."""
import time
import numpy as np
from ..o_optics.bus import Bus, WRITTEN, STOP, OBS_READY, OBS_FRAMES, OBS_GPU
from ..o_optics.scene import RenderScene, quat_mat
from . import body_spec as bs

FOVY = 1.0            # 관찰자 카메라 세로 시야(rad)
POKE_N_S = 2.0        # 찌르기 충격량 상한(N·s): 손 힘 상한 300 N × 제어 틱 10 ms의 약 0.7배


def eye_pose(P, s, pitch=0.0, yaw=0.0):
    """개체 눈 자리·자세: 몸통 자세에 고개 좌우(z축, + 왼쪽, A125)와 숙임(돈 고개의 y축, + 아래)을 더한다(렌더 눈과 같다)."""
    from .puppet import qmul
    q = qmul(qmul(P[s, 3:7].astype(float), [np.cos(yaw / 2), 0, 0, np.sin(yaw / 2)]), [np.cos(pitch / 2), 0, np.sin(pitch / 2), 0])
    return P[s, :3] + [0, 0, bs.EYE_Z - bs.TORSO['z']], q


def cam_ray(cam_q, u, v, size, fovy=FOVY):
    """화면 점(u, v: 0~1, 왼쪽 위가 0)을 지나는 시선(세계). SAPIEN 카메라는 +x를 보고 +y가 왼쪽, +z가 위다."""
    w, x, y, z = cam_q
    R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                  [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                  [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])
    fy = 0.5 * size[1] / np.tan(fovy / 2); d = np.array([1.0, -(u - 0.5) * size[0] / fy, -(v - 0.5) * size[1] / fy])
    d = R @ d; return d / np.linalg.norm(d)


def pick(P, active, cam_p, cam_q, max_d=10.0, f=None):
    """시점 앞 방향(f를 주면 그 시선)에 가장 가까운 깨어 있는 칸(특권: 정답 칸 번호를 쓴다)."""
    w, x, y, z = cam_q
    if f is None: f = np.array([1 - 2 * (y * y + z * z), 2 * (x * y + w * z), 2 * (x * z - w * y)])
    idx = np.nonzero(active)[0]
    if not len(idx): return None
    d = P[idx, :3] - cam_p; t = d @ f; perp = np.linalg.norm(d - t[:, None] * f, axis=1)
    ok = (t > 0) & (t < max_d)
    if not ok.any(): return None
    i = idx[ok][np.argmin(perp[ok] + 0.05 * t[ok])]
    return int(i), f


import os as _os
with open(_os.path.join(_os.path.dirname(__file__), 'observer_page.html'), 'rb') as _f: PAGE = _f.read()


def serve(host, port, latest, web_keys, held=None, look=None, map_png=None, cmds=None, info=None, audio=None):
    """브라우저 보기: / 페이지, /frame?n= 다음 JPEG 한 장(페이지가 쓴다), /stream MJPEG, /key?k= 키 입력(관찰자 명령 길로), /hold?k=&on= 누르고 있는 키, /look?dx=&dy=&dz= 끌기·바퀴,
    /cmd?c=&v=&u= 버튼 명령(배속 값, 시점, 화면 점 찌르기 등), /state 상태(JSON), /map 세계 지도(물리 프로세스가 보낸 PNG),
    /audio?s= 고른 개체 두 귀 소리 중 번호 s 뒤 조각들(16비트 두 채널 엇갈림, 머리 X-Seq 마지막 번호·X-Rate 표본율, 없으면 204)."""
    import threading, urllib.parse, json
    from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

    lock, given = threading.Lock(), {}                    # /frame: 보는 쪽마다 마지막으로 준 프레임 번호
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def ok(self, body, ctype):
            self.send_response(200); self.send_header('Content-Type', ctype); self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)

        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            q = urllib.parse.parse_qs(u.query)
            if u.path == '/key':
                k = q.get('k', [''])[0][:16]; web_keys.append(k); self.send_response(204); self.end_headers(); return
            if u.path == '/cmd' and cmds is not None:
                cmds.append({k: v[0][:32] for k, v in q.items()}); self.send_response(204); self.end_headers(); return
            if u.path == '/state' and info is not None:
                self.ok(json.dumps(info).encode(), 'application/json'); return
            if u.path == '/hold' and held is not None:
                k = q.get('k', [''])[0][:16]
                if k == 'all': held.clear()
                elif q.get('on', ['0'])[0] == '1': held.add(k)
                else: held.discard(k)
                self.send_response(204); self.end_headers(); return
            if u.path == '/look' and look is not None:
                try:
                    look[0] += float(q.get('dx', ['0'])[0]); look[1] += float(q.get('dy', ['0'])[0]); look[2] += float(q.get('dz', ['0'])[0])
                except ValueError: pass
                self.send_response(204); self.end_headers(); return
            if u.path == '/audio' and audio is not None:
                try: s0 = int(q.get('s', ['0'])[0])
                except ValueError: s0 = 0
                got = [c for c in list(audio['chunks']) if c[0] > s0][-5:]      # 늦은 보는 쪽은 마지막 0.5초만
                if not got: self.send_response(204); self.end_headers(); return
                body = b''.join(c[1] for c in got)
                self.send_response(200); self.send_header('Content-Type', 'application/octet-stream'); self.send_header('Cache-Control', 'no-store')
                self.send_header('X-Seq', str(got[-1][0])); self.send_header('X-Rate', str(audio['rate'])); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body); return
            if u.path == '/map.png' and map_png is not None and map_png[0] is not None:
                self.ok(map_png[0], 'image/png'); return
            if u.path == '/map':
                self.ok(MAP_PAGE, 'text/html; charset=utf-8'); return
            if u.path == '/frame':                       # 한 장씩 당겨 받기: 받은 뒤에 다음을 묻는다(느린 망에서 프레임이 쌓여 몰려오지 않는다)
                c = q.get('c', [''])[0][:32]; t0 = time.perf_counter(); jpg = None   # c: 보는 쪽 번호. 겹친 요청마다 다른(새) 프레임을 준다
                while jpg is None and time.perf_counter() - t0 < 1.0:
                    with lock:
                        if latest[0] is not None and latest[1] > given.get(c, -1): jpg, k = latest[0], latest[1]; given[c] = k
                    if jpg is None: time.sleep(0.004)
                if jpg is None: self.send_response(204); self.end_headers(); return
                self.send_response(200); self.send_header('Content-Type', 'image/jpeg'); self.send_header('Cache-Control', 'no-store')
                self.send_header('X-Frame', str(k)); self.send_header('Content-Length', str(len(jpg))); self.end_headers(); self.wfile.write(jpg); return
            if u.path == '/stream':
                self.send_response(200); self.send_header('Content-Type', 'multipart/x-mixed-replace; boundary=f'); self.send_header('Cache-Control', 'no-store'); self.end_headers(); n = -1
                try:
                    while True:
                        if latest[0] is not None and latest[1] != n:
                            n = latest[1]; jpg = latest[0]
                            self.wfile.write(b'--f\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n' % len(jpg) + jpg + b'\r\n')
                        time.sleep(0.01)
                except (BrokenPipeError, ConnectionResetError): return
            self.ok(PAGE, 'text/html; charset=utf-8')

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


MOVE, TURN, FAST = 3.0, np.radians(60.0), 5.0        # 누르고 있을 때 m/s, rad/s, Shift 배수
LOOK = 0.004                                              # 끌기 1 화소당 rad


def fly_held(state, held, dt):
    """누르고 있는 키로 자유 시점을 dt초 움직인다."""
    x, y, z, yaw, pitch = state; f = np.array([np.cos(yaw), np.sin(yaw), 0.0]); l = np.array([-np.sin(yaw), np.cos(yaw), 0.0])
    v = MOVE * (FAST if 'Shift' in held else 1.0) * dt; d = np.zeros(3)
    for k, u in (('w', f), ('s', -f), ('a', l), ('d', -l), ('r', [0, 0, 1.0]), ('f', [0, 0, -1.0])):
        if k in held: d = d + np.asarray(u, float)
    x, y, z = np.array([x, y, z]) + v * d
    yaw += TURN * dt * (('ArrowLeft' in held) - ('ArrowRight' in held))
    pitch = float(np.clip(pitch + TURN * dt * (('ArrowDown' in held) - ('ArrowUp' in held)), -1.5, 1.5))
    return [float(x), float(y), float(z), float(yaw), pitch]


MAP_PAGE = '''<!doctype html><meta charset=utf-8><title>origo map</title>
<style>body{margin:0;background:#111;color:#ddd;font:14px sans-serif}img{width:min(100vw,800px);image-rendering:pixelated;display:block}p{margin:8px}</style>
<img id=m src=/map.png><p>8 km 세계(청크 64 × 64, 위 = 북 +y). 색: 높이 음영 + 식생(초록) + 고인 물(파랑) + 눈(흰색) + 불(빨강). 노란 네모 = 상세 창, 흰 점 = 자유 시점. 10초마다 새로 그린다. <a href=/ style=color:#9cf>보기로</a></p>
<script>setInterval(()=>{document.getElementById('m').src='/map.png?'+Date.now()},10000)</script>'''.encode()


def fly_quat(yaw, pitch):
    """yaw(z 둘레) 다음 pitch(+ 아래, y 둘레). SAPIEN 카메라는 +x를 본다."""
    cy, sy, cp, sp = np.cos(yaw / 2), np.sin(yaw / 2), np.cos(pitch / 2), np.sin(pitch / 2)
    return [cy * cp, -sy * sp, cy * sp, sy * cp]


def follow_pose(P, s, fol):
    """따라가기(3인칭): 개체 몸통(가슴 높이)을 fol = [거리, yaw, pitch]로 둘러본다. (카메라 위치, [x, y, z, yaw, pitch])."""
    d, yaw, pitch = fol; t = P[s, :3] + [0, 0, 0.25]
    f = np.array([np.cos(pitch) * np.cos(yaw), np.cos(pitch) * np.sin(yaw), -np.sin(pitch)])
    c = t - d * f; return [float(c[0]), float(c[1]), float(c[2]), float(yaw), float(pitch)]


def torso_yaw(P, s):
    w, x, y, z = P[s, 3:7]; return float(np.arctan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)))


EVENTS = {'saved': '지금 상태를 저장했습니다', 'restored': '저장한 상태로 되돌렸습니다', 'no_save': '저장한 상태가 없습니다(먼저 저장하세요)',
          'restarted': '처음부터 다시 시작했습니다', 'no_restart': '이 장면은 처음부터 다시 할 수 없습니다'}


def win_key(viewer, k):
    """SAPIEN 창 키. 창이 모르는 이름('.' 등)은 안 눌린 것으로 본다(브라우저 보기에서만 쓰는 키)."""
    try: return viewer.window.key_press(k)
    except RuntimeError: return False


def main(bus_args, conn, mode='window', size=(960, 540), fps=30.0, script=None, shot=None, stream=None, cam0=None, title=None, choices=None, tools=None):
    """script: 시험용 키 입력 열[(프레임, 키)]. 창 없이도 같은 명령 길을 탄다. shot: (프레임, png 경로) 화면 저장.
    cam0: 첫 자유 시점 [x, y, z, yaw, pitch](없으면 원점 작업대를 비스듬히 내려다본다). title: 브라우저 화면 제목. choices: 고를 수 있는 장면 [[이름, 제목], ...](바꾸면 실행기 on_restart(이름)). tools: 놓을 수 있는 것 [[종류, 이름], ...](실행기 on_command)."""
    import sapien
    bus = Bus(*bus_args)
    pkg = conn.recv(); rs = RenderScene(pkg, bus.n_slots, shadows=True); torso = pkg.get('obs_torso', pkg['torso_slots'])
    viewer = cam = None
    if mode == 'window':
        from sapien.utils import Viewer
        viewer = Viewer(resolutions=size); viewer.set_scene(rs.scene); viewer.set_camera_xyz(-8, 0, 4); viewer.set_camera_rpy(0, -0.35, 0)
        if cam0 is not None: viewer.set_camera_pose(sapien.Pose(cam0[:3], fly_quat(*cam0[3:])))
    else:
        cam = rs.scene.add_camera('observer', size[0], size[1], FOVY, 0.1, 6000.0); cam.set_local_pose(sapien.Pose([-8, 0, 4], [0.985, 0, 0.174, 0]))   # 먼 경치(8 km)까지
    bus.ctr[OBS_READY] = 1
    view, paused, speed, frame = -1, False, 1.0, 0
    keys = dict(script or [])
    last = None
    home = list(cam0) if cam0 is not None else [-1.6, -1.2, 1.9, 0.46, 0.42]
    latest, web_keys, cam_state, now = [None, 0], [], list(home), set()   # 브라우저 첫 시점
    held, look, map_png, sent_chunk, cmds = set(), [0.0, 0.0, 0.0], [None], None, []
    mode_v, fol = 'free', [2.2, 0.0, 0.35]                                 # 시점: free 자유, follow 따라가기, eye 개체 눈, play 조종(3인칭)
    play_t, sent_drive, player = None, None, None                           # 조종을 부른 벽시계, 마지막으로 보낸 걷기 명령, 실행기가 알린 조종 개체
    info = dict(title=title or 'origo', paused=False, speed=1.0, view='free', agent=0, agents=len(torso), real=None, status={}, events=[], seq=0, size=list(size), choices=choices or [], tools=tools or [])
    hist = []                                                              # (벽시계, 모의 시간): 실제 배속
    def note(text):
        info['seq'] += 1; info['events'] = (info['events'] + [[info['seq'], text]])[-8:]
    import collections
    audio = dict(seq=0, rate=16000, chunks=collections.deque(maxlen=20))   # 듣기(후속 14): 물리 프로세스가 0.1초마다 보낸 조각
    if stream:
        serve(stream[0], int(stream[1]), latest, web_keys, held, look, map_png, cmds, info, audio)
        if cam is not None: cam.set_local_pose(sapien.Pose(cam_state[:3], fly_quat(*cam_state[3:])))
    def set_cam(st):
        if cam is not None: cam.set_local_pose(sapien.Pose(st[:3], fly_quat(*st[3:])))
        elif viewer is not None: viewer.set_camera_pose(sapien.Pose(st[:3], fly_quat(*st[3:])))
    while not bus.ctr[STOP] and not (viewer is not None and viewer.closed):
        t0 = time.perf_counter()
        while conn.poll():
            m = conn.recv()
            if rs.apply(m): pass
            elif m[0] == 'map': map_png[0] = m[1]
            elif m[0] == 'audio': audio['seq'] += 1; audio['rate'] = int(m[1]); audio['chunks'].append((audio['seq'], m[2]))
            elif m[0] == 'status':
                st = m[1]; ev = st.pop('event', None); was = info['status'].get('scene'); info['status'] = st
                switched = ev == 'restarted' and was is not None and st.get('scene') != was    # 다른 실험으로 바꿨다(같은 장면 '처음부터'와 알림·시점이 다르다)
                hist.append((time.perf_counter(), st['t'])); hist[:] = [h for h in hist if hist[-1][0] - h[0] < 3.0]
                if len(hist) > 1 and hist[-1][0] - hist[0][0] > 0.5 and not paused: info['real'] = round((hist[-1][1] - hist[0][1]) / (hist[-1][0] - hist[0][0]), 2)
                if switched: note('장면을 바꿨습니다: ' + st.get('title', st['scene']))
                elif ev in EVENTS: note(EVENTS[ev])
                elif ev and ev.startswith('poked:'): note('찔렀습니다: ' + ev[6:])
                elif ev and ev.startswith('note:'): note(ev[5:])
                player = st.get('player')
                if ev in ('restored', 'restarted'): hist.clear()
                if switched and st.get('home'):                       # 그 실험의 첫 시점으로
                    home = list(st['home'])
                    if mode_v == 'free': cam_state = list(home); set_cam(cam_state)
            elif m[0] == 'reset':                                # 복원: 장면 전체를 다시 만든다
                pose = cam.get_local_pose() if cam is not None else None
                rs = RenderScene(m[1], bus.n_slots, shadows=True); torso = m[1].get('obs_torso', m[1]['torso_slots']); last = None; info['agents'] = len(torso)
                if viewer is not None: viewer.set_scene(rs.scene)
                else: cam = rs.scene.add_camera('observer', size[0], size[1], FOVY, 0.1, 6000.0); cam.set_local_pose(pose)
        if view >= len(torso): view = len(torso) - 1
        if mode_v == 'play' and view < 0 and player is not None and player < len(torso):   # 실행기가 조종 개체를 알렸다: 그 등 뒤에서 본다
            view = player; fol[:] = [3.0, torso_yaw(bus.pose, torso[view]), 0.3]
        if mode_v == 'play' and view < 0 and time.perf_counter() - play_t > 3.0: mode_v = 'free'; conn.send(('play_stop',))   # 조종할 개체를 못 만들었다(알림이 이유를 말한다)
        if not torso and mode_v not in ('free', 'play'): mode_v = 'free'; view = -1
        P = bus.pose.copy(); A = bus.active.copy(); R = bus.rev.copy(); tick = int(bus.ctr[WRITTEN])
        if tick >= 0:
            try: rs.update(P, R, A, last is None or tick // 500 != last // 500, {int(torso[i]): float(bus.gaze_yaw[i]) for i in range(min(len(torso), len(bus.gaze_yaw)))})
            except RuntimeError: pass                          # 새 메시가 오는 중: 이 프레임은 앞 장면을 그린다
            last = tick
        now = set()
        while web_keys: now.add(web_keys.pop(0))
        todo = []
        while cmds: todo.append(cmds.pop(0))
        pressed = lambda k: keys.get(frame) == k or k in now or (viewer is not None and win_key(viewer, k))
        MOVES = {'w', 'a', 's', 'd', 'r', 'f'}
        cur = follow_pose(P, torso[view], fol) if mode_v == 'follow' and view >= 0 else cam_state
        if mode_v == 'follow' and (now | held) & MOVES:          # 따라가다 움직이면 그 자리에서 자유 시점으로
            cam_state = list(cur); mode_v = 'free'; view = -1
        moved = False
        if cam is not None and mode_v == 'free' and now & (MOVES | {'ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'}):
            for k in now: cam_state = fly(cam_state, k)
            moved = True
        if mode_v in ('follow', 'play'):
            arrows = {'ArrowLeft': (1, 0), 'ArrowRight': (-1, 0), 'ArrowUp': (0, -1), 'ArrowDown': (0, 1)}
            for k, (dy, dp) in arrows.items():
                if k in held or k in now: fol[1] += TURN / fps * dy; fol[2] = float(np.clip(fol[2] + TURN / fps * dp, -1.2, 1.5))
            fol[1] -= LOOK * look[0]; fol[2] = float(np.clip(fol[2] + LOOK * look[1], -1.2, 1.5)); fol[0] = float(np.clip(fol[0] * 0.87 ** look[2], 0.5, 30.0))
            look[0] = look[1] = look[2] = 0.0
        elif cam is not None and mode_v == 'free' and (held - {'Shift'} or look[0] or look[1] or look[2]):
            cam_state = fly_held(cam_state, set(held), 1.0 / fps)
            cam_state[3] -= LOOK * look[0]; cam_state[4] = float(np.clip(cam_state[4] + LOOK * look[1], -1.5, 1.5))
            if look[2]:                                               # 바퀴: 보는 쪽으로 앞뒤(Shift면 5배)
                y_, p_ = cam_state[3], cam_state[4]; f_ = np.array([np.cos(p_) * np.cos(y_), np.cos(p_) * np.sin(y_), -np.sin(p_)])
                cam_state[:3] = (np.array(cam_state[:3]) + 0.5 * look[2] * (FAST if 'Shift' in held else 1.0) * f_).tolist()
            look[0] = look[1] = look[2] = 0.0
            moved = True
        elif mode_v != 'free': look[0] = look[1] = look[2] = 0.0
        def cam_now():
            cp = viewer.window.get_camera_pose() if viewer is not None else cam.get_local_pose(); return np.array(cp.p), np.array(cp.q)
        def go(c, v=None):
            nonlocal paused, speed, view, mode_v, cam_state, moved, play_t, sent_drive
            if mode_v == 'play' and c in ('follow', 'eye', 'free', 'home', 'play'):
                conn.send(('play_stop',)); cam_state = follow_pose(P, torso[view], fol) if view >= 0 else cam_state; mode_v = 'free'; view = -1
                if c in ('free', 'play') and v is None: set_cam(cam_state); return   # 조종 단추를 다시 누르면 그만
            if c == 'pause': paused = not paused if v is None else v == '1'; conn.send(('pause', paused))
            elif c == 'step':
                if not paused: paused = True; conn.send(('pause', True))
                conn.send(('step', int(float(v or 10))))
            elif c == 'speed': speed = float(np.clip(float(v), 0.125, 64.0)); conn.send(('speed', speed))
            elif c in ('follow', 'eye'):
                if not torso: note('이 장면에는 개체가 없습니다'); return
                k = view if view >= 0 else 0
                if v is not None: k = int(v) % len(torso)
                elif mode_v == c: k = (k + 1) % len(torso)               # 같은 시점을 다시 누르면 다음 개체
                if c == 'follow' and (mode_v != 'follow' or k != view): fol[1] = torso_yaw(P, torso[k]) + np.pi - 0.6; fol[2] = 0.35; fol[0] = 2.2   # 오른쪽 앞에서 비스듬히
                view, mode_v = k, c
            elif c == 'free':
                if mode_v == 'follow' and view >= 0: cam_state = follow_pose(P, torso[view], fol)
                mode_v = 'free'; view = -1
                if cam is not None: set_cam(cam_state)          # 창 보기는 자기 카메라를 그대로 둔다
            elif c == 'home': mode_v = 'free'; view = -1; cam_state = list(home); set_cam(cam_state); moved = True
            elif c == 'listen':                                   # v: 개체 번호, −1이면 끈다(후속 14)
                try: k = int(v)
                except (TypeError, ValueError): return
                conn.send(('listen', k)); audio['chunks'].clear()
            elif c == 'save': conn.send(('save',))
            elif c == 'restore': conn.send(('restore',))
            elif c == 'restart': conn.send(('restart',))
            elif c == 'scene' and v in [k for k, _ in info['choices']]: conn.send(('restart', v)); note('장면을 바꾸는 중…')
            elif c == 'play' and info['tools']:                    # v: 개체 번호(없으면 첫 개체, 개체가 없으면 화면 가운데 땅에 사람을 놓는다)
                p_, q_ = cam_now(); conn.send(('play', None if v is None else int(v), p_.tolist(), cam_ray(q_, 0.5, 0.5, size).tolist(), cam_state[3]))
                mode_v, view, play_t, sent_drive = 'play', -1, time.perf_counter(), None
            elif c == 'act' and mode_v == 'play' and v in ('grab', 'squat'): conn.send(('act', v))
            elif c == 'head' and mode_v == 'play' and v in ('left', 'right'): conn.send(('head', v))
        for c in todo:
            name = c.get('c')
            if name == 'poke':
                cp = viewer.window.get_camera_pose() if viewer is not None else cam.get_local_pose()
                try: u, v = float(c.get('u', 0.5)), float(c.get('v', 0.5))
                except ValueError: continue
                hit = pick(P, A, np.array(cp.p), np.array(cp.q), f=cam_ray(np.array(cp.q), u, v, size))
                if hit: conn.send(('poke', hit[0], (POKE_N_S * hit[1]).tolist(), P[hit[0], :3].tolist()))
                else: note('찌를 물체가 없습니다(10 m 안, 움직일 수 있는 것)')
            elif name == 'place' and info['tools']:
                p_, q_ = cam_now()
                try: u, v = float(c.get('u', 0.5)), float(c.get('v', 0.5))
                except ValueError: continue
                d_ = cam_ray(q_, u, v, size); conn.send(('place', c.get('k'), p_.tolist(), d_.tolist(), float(np.arctan2(d_[1], d_[0]))))
            elif name: go(name, c.get('v'))
        if moved and mode_v == 'free':
            set_cam(cam_state)
            ch = (int(np.floor((cam_state[0] + 64.0) / 128.0)), int(np.floor((cam_state[1] + 64.0) / 128.0)))
            if ch != sent_chunk: conn.send(('cam', cam_state[0], cam_state[1])); sent_chunk = ch
        if pressed('space'): go('pause')
        if pressed('.'): go('step')
        if pressed('n'): go('speed', min(speed * 2, 64.0))
        if pressed('b'): go('speed', max(speed / 2, 0.125))
        if pressed('c'): go('eye')
        if pressed('t'): go('follow')
        if pressed('e'): go('act', 'grab')
        if pressed('z'): go('act', 'squat')
        if pressed('['): go('head', 'left')
        if pressed(']'): go('head', 'right')
        if pressed('v'): go('free')
        if pressed('0'): go('home')
        if pressed('k'): go('save')
        if pressed('l'): go('restore')
        if mode_v == 'eye' and view >= 0:
            p, q = eye_pose(P, torso[view], float(bus.gaze[view]), float(bus.gaze_yaw[view]))
            viewer.set_camera_pose(sapien.Pose(p, q)) if viewer is not None else cam.set_local_pose(sapien.Pose(p, q))
        elif mode_v in ('follow', 'play') and view >= 0: set_cam(follow_pose(P, torso[view], fol))
        if mode_v == 'play':                                        # 걷기 명령: 누른 키 + 카메라 yaw(몸이 그쪽으로 돈다). 바뀔 때만 보낸다
            dr = (float(('w' in held) - ('s' in held)), float(('a' in held) - ('d' in held)), round(float(fol[1]), 2), 'Shift' in held)
            if dr != sent_drive: conn.send(('drive', *dr)); sent_drive = dr
        if pressed('g'):
            cp = viewer.window.get_camera_pose() if viewer is not None else cam.get_local_pose()
            hit = pick(P, A, np.array(cp.p), np.array(cp.q))
            if hit: conn.send(('poke', hit[0], (POKE_N_S * hit[1]).tolist(), P[hit[0], :3].tolist()))
            elif stream: note('찌를 물체가 없습니다(10 m 안, 움직일 수 있는 것)')
        info.update(paused=paused, speed=speed, view=mode_v, agent=max(view, 0))
        if paused: info['real'] = 0.0
        cp = viewer.window.get_camera_pose() if viewer is not None else cam.get_local_pose()
        rs.aim(np.array(cp.p) + 4.0 * quat_mat(np.array(cp.q)[None])[0][:, 0])   # 그림자 범위(±40 m)를 보는 곳 앞 4 m에
        if viewer is not None:
            rs.scene.update_render(); viewer.render()
        else:
            rs.scene.update_render(); cam.take_picture(); pic = cam.get_picture('Color')
            if stream:
                import cv2
                rgb = (np.clip(pic[..., :3], 0, 1) * 255).astype(np.uint8)
                latest[0] = cv2.imencode('.jpg', cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes(); latest[1] += 1
        if shot and frame == shot[0]:
            from PIL import Image
            pic = viewer.window.get_picture('Color') if viewer is not None else cam.get_picture('Color')
            Image.fromarray((np.clip(pic[..., :3], 0, 1) * 255).astype(np.uint8)).save(shot[1])
        frame += 1; bus.ctr[OBS_FRAMES] = frame
        if frame == 60:
            from ..o_optics.render import gpu_mib
            bus.ctr[OBS_GPU] = gpu_mib(_os.getpid())
        dt = 1.0 / fps - (time.perf_counter() - t0)
        if dt > 0: time.sleep(dt)
    if viewer is not None: viewer.close()
    bus.close()
