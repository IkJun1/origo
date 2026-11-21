"""관찰자 프로세스(I03, ARCHITECTURE 4.1절): 자유 시점 ↔ 캐릭터 시점, 재생·정지·배속, 저장·복원, 힘으로 찌르기.
정답(몸체 칸)을 볼 수 있는 특권 뷰다. 상태는 바꾸지 않고 명령만 물리 프로세스로 보낸다. 렌더와 같은 공유 메모리 자세를 읽는다.
키: space 정지/재생, n 빠르게, b 느리게, c 다음 개체 시점, v 자유 시점, g 앞의 물체를 찌름, k 저장, l 복원."""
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


def main(bus_args, conn, mode='window', size=(960, 540), fps=30.0, script=None, shot=None):
    """script: 시험용 키 입력 열[(프레임, 키)]. 창 없이도 같은 명령 길을 탄다. shot: (프레임, png 경로) 화면 저장."""
    import sapien
    bus = Bus(*bus_args[:3], name=bus_args[3])
    pkg = conn.recv(); rs = RenderScene(pkg, bus.n_slots); torso = pkg['torso_slots']
    viewer = cam = None
    if mode == 'window':
        from sapien.utils import Viewer
        viewer = Viewer(resolutions=size); viewer.set_scene(rs.scene); viewer.set_camera_xyz(-8, 0, 4); viewer.set_camera_rpy(0, -0.35, 0)
    else:
        cam = rs.scene.add_camera('observer', size[0], size[1], 1.0, 0.05, 300.0); cam.set_local_pose(sapien.Pose([-8, 0, 4], [0.985, 0, 0.174, 0]))
    bus.ctr[OBS_READY] = 1
    view, paused, speed, frame = -1, False, 1.0, 0
    keys = dict(script or [])
    last = None
    while not bus.ctr[STOP] and not (viewer is not None and viewer.closed):
        t0 = time.perf_counter()
        while conn.poll():
            m = conn.recv()
            if m[0] == 'mesh': rs.set_mesh(*m[1:])
            elif m[0] == 'remove': rs.remove(m[1])
            elif m[0] == 'color': rs.set_color(m[1], m[2])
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
        pressed = lambda k: keys.get(frame) == k or (viewer is not None and viewer.window.key_press(k))
        if pressed('space'): paused = not paused; conn.send(('pause', paused))
        if pressed('n'): speed = min(speed * 2, 64.0); conn.send(('speed', speed))
        if pressed('b'): speed = max(speed / 2, 0.125); conn.send(('speed', speed))
        if pressed('c'): view = (view + 1) % len(torso)
        if pressed('v'): view = -1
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
            rs.scene.update_render(); cam.take_picture(); cam.get_picture('Color')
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
