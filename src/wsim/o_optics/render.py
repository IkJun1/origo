"""렌더 프로세스(4.1절): 상태를 바꾸지 않는다. 받음: 자세·revision(공유 메모리), 메시(파이프). 보냄: 개체 카메라 영상(공유 메모리)."""
import time
import numpy as np
from .bus import Bus, WRITTEN, TAKEN, RENDERED, STOP, RENDER_READY, RENDER_GPU, E_BAD, E_CHECKED, TILE_REBUILDS, RENDER_US, RENDER_FRAMES, RENDER_MAX_US
from .scene import RenderScene
from ..i_interface import body_spec as bs

MERGE_TICKS = 500       # 잠든 물체 편입 주기(모의 1초)


def gpu_mib(pid):
    """이 프로세스의 GPU 메모리(MiB). nvidia-smi 표의 그래픽(G)·연산(C) 행 모두(stage2 gpu_mem과 같은 방법)."""
    import re, subprocess
    out = subprocess.run(['nvidia-smi'], capture_output=True, text=True).stdout
    return sum(int(m.group(2)) for l in out.splitlines() if (m := re.match(r'\|\s+\d+\s+\S+\s+\S+\s+(\d+)\s+[CG+]+\s+.*?(\d+)MiB\s*\|', l)) and int(m.group(1)) == pid)


def main(bus_args, conn, e_every=0):
    import os
    bus = Bus(*bus_args[:3], name=bus_args[3])
    pkg = conn.recv()
    rs = RenderScene(pkg, bus.n_slots); sapien = rs.sapien
    cams = [rs.scene.add_camera(f'eye{k}', bus.res, bus.res, bs.CAMERA['fov'], 0.05, 200.0) for k in range(bus.n_cams)]
    torso = pkg['torso_slots']; eye = np.array([0.0, 0.0, bs.EYE_Z - bs.TORSO['z']])
    bus.ctr[RENDER_READY] = 1
    frames = 0; last = None
    while not bus.ctr[STOP]:
        while conn.poll():                                   # ('mesh', 칸, rev, 삼각형) 또는 ('reset', 전체 장면)
            m = conn.recv()
            if rs.apply(m): pass
            else:
                rs = RenderScene(m[1], bus.n_slots); torso = m[1]['torso_slots']; last = None
                cams = [rs.scene.add_camera(f'eye{k}', bus.res, bus.res, bs.CAMERA['fov'], 0.05, 200.0) for k in range(bus.n_cams)]
        if bus.ctr[WRITTEN] <= bus.ctr[TAKEN]: time.sleep(0); continue
        t0 = time.perf_counter()
        tick = int(bus.ctr[WRITTEN]); G = bus.gaze.copy(); P = bus.pose.copy(); R = bus.rev.copy(); A = bus.active.copy(); bus.ctr[TAKEN] = tick
        merge = last is None or (tick // MERGE_TICKS) != (last // MERGE_TICKS)
        while True:                                          # 낡은 형상을 그리지 않는다: 새 메시가 올 때까지 같은 프레임을 기다린다
            try:
                rs.update(P, R, A, merge); break
            except RuntimeError:
                while not conn.poll(0.01):
                    if bus.ctr[STOP]: bus.close(); return
                m = conn.recv()
                rs.apply(m)
        last = tick
        for k, c in enumerate(cams):                         # 눈: 몸통 자세(yaw) + 눈 높이, 몸통 앞(x)을 본다
            qt = P[torso[k], 3:7]; g = float(G[k]); qg = np.array([np.cos(g / 2), 0, np.sin(g / 2), 0])       # 고개 숙임: 몸통 y축 둘레(+ 아래)
            q = np.array([qt[0] * qg[0] - qt[2] * qg[2], qt[1] * qg[0] - qt[3] * qg[2], qt[0] * qg[2] + qt[2] * qg[0], qt[3] * qg[0] + qt[1] * qg[2]])   # qt ⊗ qg
            c.set_local_pose(sapien.Pose(P[torso[k], :3] + eye, q))
        rs.scene.update_render()
        for c in cams: c.take_picture()
        for k, c in enumerate(cams):
            sl = bus.img_slot(tick)
            bus.img[sl, k] = (c.get_picture('Color')[..., :3] * 255).astype(np.uint8)   # 값은 이미 [0, 1]
            bus.img_tick[sl, k] = tick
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
