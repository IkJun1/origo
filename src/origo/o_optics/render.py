"""렌더 프로세스(4.1절): 상태를 바꾸지 않는다. 받음: 자세·revision(공유 메모리), 메시(파이프). 보냄: 개체 카메라 영상(공유 메모리)."""
import time
import numpy as np
from .bus import Bus, WRITTEN, TAKEN, RENDERED, STOP, RENDER_READY, RENDER_GPU, E_BAD, E_CHECKED, TILE_REBUILDS, RENDER_US, RENDER_FRAMES, RENDER_MAX_US
from .scene import RenderScene, quat_mat
from ..i_interface import body_spec as bs
from ..i_interface.puppet import qmul

EYE_SHADOW_MAP = 2048  # 80 m 상자에 4 cm/화소(기본 눈 128²의 5 m 앞 화소 약 4.7 cm). 4096은 P08에서 렌더가 프레임 8 ms 한도에 닿았다(A119)
MERGE_TICKS = 500       # 잠든 물체 편입 주기(모의 1초)


def gpu_mib(pid):
    """이 프로세스의 GPU 메모리(MiB). nvidia-smi 표의 그래픽(G)·연산(C) 행 모두(stage2 gpu_mem과 같은 방법)."""
    import re, subprocess
    out = subprocess.run(['nvidia-smi'], capture_output=True, text=True).stdout
    return sum(int(m.group(2)) for l in out.splitlines() if (m := re.match(r'\|\s+\d+\s+\S+\s+\S+\s+(\d+)\s+[CG+]+\s+.*?(\d+)MiB\s*\|', l)) and int(m.group(1)) == pid)


class Eyes:
    """개체 눈 카메라 영상 읽기: 카메라마다 그려 내려받는다(카메라 하나 약 0.43 ms, 8대 3.4 ms). 색은 8비트(r8g8b8a8unorm)로 받는다.
    카메라 묶음(RenderSystemGroup, A78)은 쓰지 않는다: 묶음을 한 번 만들면 그 장면의 카메라 자세가 그때 값에 멈췄다(set_local_pose가 그림에 안 닿음,
    하나씩 그려도 같음). 그래서 A78 뒤로 개체 눈이 첫 판의 자리·방향만 봤다(A114 고침, test_o01이 고개 숙임으로 잡는다)."""
    def __init__(self, rs, cams): self.cams = cams

    def read(self):
        """scene.update_render() 뒤에 부른다. (카메라 수, h, w, 3) uint8."""
        for c in self.cams: c.take_picture()
        return np.stack([c.get_picture('Color')[..., :3] for c in self.cams])


def aim_shadow(rs, T):
    """해 그림자 상자(O02)를 개체들 가운데에 두고, 모두 들어가게 반폭을 넓힌다(40 m 아래로는 줄이지 않는다).
    가운데는 2 m, 반폭은 10 m 격자에 맞춘다: 지금 자세만의 함수라 복원한 렌더도 같은 그림자를 그린다(지난 값에 따른 문턱을 두면 복원 뒤 영상이 달랐다)."""
    c = np.round((T.min(0) + T.max(0)) / 4.0) * 2.0; h = max(40.0, np.ceil((float(np.ptp(T[:, :2], axis=0).max()) / 2 + 20.0) / 10.0) * 10.0)
    if list(c) != rs.sun_at: rs.aim(c)
    if rs.sun.shadow_half_size != h: rs.sun.set_shadow_half_size(h)


def main(bus_args, conn, e_every=0):
    import os
    bus = Bus(*bus_args)
    pkg = conn.recv()
    import sapien as _sapien
    _sapien.render.set_picture_format('Color', 'r8g8b8a8unorm')           # 8비트 색(A78): B가 받는 영상이 원래 uint8이다
    rs = RenderScene(pkg, bus.n_slots, shadows=True, shadow_map=EYE_SHADOW_MAP); sapien = rs.sapien
    # 카메라 번호 = 개체 × eyes + 눈. 사람 사양(B BD2): 왼·오른 넓은 시야, 왼·오른 오목(눈 사이 6.4 cm, 같은 묶음이라 오목도 넓은 시야 해상도로 그리고 B가 줄인다)
    fovs, eye_y = (bs.HUMAN['fov'], bs.HUMAN['eye_y']) if bus.eyes > 1 else ((bs.CAMERA['fov'],), (0.0,))
    add_cams = lambda rs: [rs.scene.add_camera(f'eye{k}_{e}', bus.res, bus.res, fovs[e], 0.05, 200.0) for k in range(bus.n_cams) for e in range(bus.eyes)]
    cams = add_cams(rs)
    torso = pkg['torso_slots']; eye = np.array([0.0, 0.0, bs.EYE_Z - bs.TORSO['z']])
    eyes = Eyes(rs, cams)
    bus.ctr[RENDER_READY] = 1
    frames = 0; last = None
    def take(m):                                         # ('mesh', 칸, rev, 삼각형) 또는 ('reset', 전체 장면). 새 장면이면 True
        nonlocal rs, torso, cams, eyes, last
        if rs.apply(m): return False
        rs = RenderScene(m[1], bus.n_slots, shadows=True, shadow_map=EYE_SHADOW_MAP); torso = m[1]['torso_slots']; last = None
        cams = add_cams(rs); eyes = Eyes(rs, cams); bus.ctr[RENDER_READY] = 1   # 새 장면 준비(Env 되돌리기가 기다린다, A147)
        return True
    while not bus.ctr[STOP]:
        while conn.poll(): take(conn.recv())
        if bus.ctr[WRITTEN] <= bus.ctr[TAKEN]: time.sleep(0); continue
        t0 = time.perf_counter()
        tick = int(bus.ctr[WRITTEN]); G = bus.gaze.copy(); Y = bus.gaze_yaw.copy(); P = bus.pose.copy(); R = bus.rev.copy(); A = bus.active.copy(); bus.ctr[TAKEN] = tick
        merge = last is None or (tick // MERGE_TICKS) != (last // MERGE_TICKS)
        while True:                                          # 낡은 형상을 그리지 않는다: 새 메시가 올 때까지 같은 프레임을 기다린다
            try:
                rs.update(P, R, A, merge, {int(torso[k]): float(Y[k]) for k in range(min(len(torso), len(Y)))}); break
            except RuntimeError:
                while not conn.poll(0.01):
                    if bus.ctr[STOP]: bus.close(); return
                if take(conn.recv()): R = np.zeros_like(R)          # 새 장면(사체·도착, A152)은 이 프레임보다 새 판이고 기다리던 메시를 담고 있다: 판을 따지지 않고 그린다
        last = tick
        if len(torso): aim_shadow(rs, P[torso, :3])
        for i, c in enumerate(cams):                         # 눈: 몸통 자세(yaw) + 눈 높이, 몸통 앞(x)을 본다. 두 눈은 몸통 y로 ±3.2 cm
            k, e = divmod(i, bus.eyes)
            g, y = float(G[k]), float(Y[k])
            qh = qmul(P[torso[k], 3:7].astype(float), np.array([np.cos(y / 2), 0, 0, np.sin(y / 2)]))      # 고개 좌우(A125): 몸통 z축 둘레(+ 왼쪽)
            q = qmul(qh, np.array([np.cos(g / 2), 0, np.sin(g / 2), 0]))                                    # 그다음 숙임: 돈 고개의 y축 둘레(+ 아래)
            off = eye + (quat_mat(qh[None])[0] @ [0.0, eye_y[e], 0.0] if eye_y[e] else 0.0)
            c.set_local_pose(sapien.Pose(P[torso[k], :3] + off, q))
        rs.scene.update_render()
        imgs = eyes.read(); sl = bus.img_slot(tick)
        bus.img[sl, :len(cams)] = imgs; bus.img_tick[sl, :len(cams)] = tick
        if e_every and frames % e_every == 0:                # E 검사: 렌더에 넣은 자세 = 물리가 쓴 자세(단정밀도 비트)
            bad = 0
            for s in np.nonzero(rs.free_)[0]:
                got = np.concatenate([rs.ent[int(s)].pose.p, rs.ent[int(s)].pose.q]).astype(np.float32)
                bad += not np.array_equal(got.view(np.uint32), P[s].view(np.uint32))
            bus.ctr[E_BAD] += bad; bus.ctr[E_CHECKED] += 1
        bus.ctr[TILE_REBUILDS] = rs.rebuilds
        bus.ctr[RENDERED] = tick; frames += 1
        us = int((time.perf_counter() - t0) * 1e6); bus.ctr[RENDER_US] += us; bus.ctr[RENDER_FRAMES] += 1
        if frames > 40: bus.ctr[RENDER_MAX_US] = max(bus.ctr[RENDER_MAX_US], us)
        if frames == 50: bus.ctr[RENDER_GPU] = gpu_mib(os.getpid())
    bus.close()
