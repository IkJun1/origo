"""렌더 프로세스(4.1절): 상태를 바꾸지 않는다. 받음: 자세·revision(공유 메모리), 메시(파이프). 보냄: 개체 카메라 영상(공유 메모리)."""
import time
import numpy as np
from .bus import Bus, WRITTEN, TAKEN, RENDERED, STOP, RENDER_READY, RENDER_GPU, E_BAD, E_CHECKED, TILE_REBUILDS, RENDER_US, RENDER_FRAMES, RENDER_MAX_US, RENDER_GROUP
from .scene import RenderScene, quat_mat
from ..i_interface import body_spec as bs

MERGE_TICKS = 500       # 잠든 물체 편입 주기(모의 1초)


def gpu_mib(pid):
    """이 프로세스의 GPU 메모리(MiB). nvidia-smi 표의 그래픽(G)·연산(C) 행 모두(stage2 gpu_mem과 같은 방법)."""
    import re, subprocess
    out = subprocess.run(['nvidia-smi'], capture_output=True, text=True).stdout
    return sum(int(m.group(2)) for l in out.splitlines() if (m := re.match(r'\|\s+\d+\s+\S+\s+\S+\s+(\d+)\s+[CG+]+\s+.*?(\d+)MiB\s*\|', l)) and int(m.group(1)) == pid)


class Eyes:
    """개체 눈 카메라 영상 읽기(A78). 카메라 하나마다 그리기·기다리기·내려받기에 약 0.43 ms가 고정으로 들어(빈 장면에서도 8대 3.4 ms)
    SAPIEN 카메라 묶음(RenderCameraGroup)으로 한 번에 그리고 CUDA 드라이버(cuMemcpyDtoH)로 한 번에 내려받는다(8대 약 0.6 ms).
    첫 판과 그 뒤 200판마다 두 길로 다 그려 비트가 같은지 본다(E 등급). 다르거나 묶음을 못 만들면 그 뒤로 하나씩 그린다. 색은 8비트(r8g8b8a8unorm)로 받는다."""
    CHECK = 200
    def __init__(self, rs, cams):
        self.rs, self.cams, self.group, self.n = rs, cams, None, 0

    def _make_group(self):
        """카메라 묶음은 장면을 한 번 그린 뒤(update_render 뒤 첫 read)에 만든다: 장면을 만들자마자 묶으면 묶음 그림도, 그 뒤 하나씩 그린 그림도
        깨졌다(눈높이에 땅 가장자리 줄만 보임). 세계를 300틱 넘게 돌린 뒤 러너를 띄우면(잠든 물체가 타일로 새로 붙음) 깨지지 않아 시험이 놓쳤다."""
        try:
            import ctypes
            self.cu = ctypes.CDLL('libcuda.so.1'); self.ct = ctypes
            g = self.rs.sapien.render.RenderSystemGroup([self.rs.scene.render_system]); self.group = (g, g.create_camera_group(self.cams, ['Color']))
        except Exception:
            self.group = None

    def one_by_one(self):
        for c in self.cams: c.take_picture()
        return np.stack([c.get_picture('Color')[..., :3] for c in self.cams])

    def grouped(self):
        ct = self.ct; _, cg = self.group; cg.take_picture(); a = cg.get_picture_cuda('Color'); ci = a.__cuda_array_interface__
        out = np.empty(ci['shape'], np.dtype(ci['typestr']))
        if self.cu.cuCtxSynchronize() != 0 or self.cu.cuMemcpyDtoH_v2(out.ctypes.data_as(ct.c_void_p), ct.c_uint64(ci['data'][0]), ct.c_size_t(out.nbytes)) != 0:
            raise RuntimeError('cuda copy failed')
        return out[..., :3]

    def read(self):
        """scene.update_render() 뒤에 부른다. (카메라 수, h, w, 3) uint8."""
        n = self.n; self.n += 1
        if n == 0: self._make_group()
        if self.group is not None and n % self.CHECK == 0:
            try:
                a = self.grouped(); b = self.one_by_one()
                if not np.array_equal(a, b): self.group = None
                return b
            except Exception:
                self.group = None
        return self.grouped() if self.group is not None else self.one_by_one()


def main(bus_args, conn, e_every=0):
    import os
    bus = Bus(*bus_args)
    pkg = conn.recv()
    import sapien as _sapien
    _sapien.render.set_picture_format('Color', 'r8g8b8a8unorm')           # 8비트 색(A78): B가 받는 영상이 원래 uint8이다
    rs = RenderScene(pkg, bus.n_slots); sapien = rs.sapien
    # 카메라 번호 = 개체 × eyes + 눈. 사람 사양(B BD2): 왼·오른 넓은 시야, 왼·오른 오목(눈 사이 6.4 cm, 같은 묶음이라 오목도 넓은 시야 해상도로 그리고 B가 줄인다)
    fovs, eye_y = (bs.HUMAN['fov'], bs.HUMAN['eye_y']) if bus.eyes > 1 else ((bs.CAMERA['fov'],), (0.0,))
    add_cams = lambda rs: [rs.scene.add_camera(f'eye{k}_{e}', bus.res, bus.res, fovs[e], 0.05, 200.0) for k in range(bus.n_cams) for e in range(bus.eyes)]
    cams = add_cams(rs)
    torso = pkg['torso_slots']; eye = np.array([0.0, 0.0, bs.EYE_Z - bs.TORSO['z']])
    eyes = Eyes(rs, cams)
    bus.ctr[RENDER_READY] = 1
    frames = 0; last = None
    while not bus.ctr[STOP]:
        while conn.poll():                                   # ('mesh', 칸, rev, 삼각형) 또는 ('reset', 전체 장면)
            m = conn.recv()
            if rs.apply(m): pass
            else:
                rs = RenderScene(m[1], bus.n_slots); torso = m[1]['torso_slots']; last = None
                cams = add_cams(rs); eyes = Eyes(rs, cams)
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
        for i, c in enumerate(cams):                         # 눈: 몸통 자세(yaw) + 눈 높이, 몸통 앞(x)을 본다. 두 눈은 몸통 y로 ±3.2 cm
            k, e = divmod(i, bus.eyes)
            qt = P[torso[k], 3:7]; g = float(G[k]); qg = np.array([np.cos(g / 2), 0, np.sin(g / 2), 0])       # 고개 숙임: 몸통 y축 둘레(+ 아래)
            q = np.array([qt[0] * qg[0] - qt[2] * qg[2], qt[1] * qg[0] - qt[3] * qg[2], qt[0] * qg[2] + qt[2] * qg[0], qt[3] * qg[0] + qt[1] * qg[2]])   # qt ⊗ qg
            off = eye + (quat_mat(qt[None].astype(float))[0] @ [0.0, eye_y[e], 0.0] if eye_y[e] else 0.0)
            c.set_local_pose(sapien.Pose(P[torso[k], :3] + off, q))
        rs.scene.update_render()
        imgs = eyes.read(); sl = bus.img_slot(tick)
        bus.img[sl, :len(cams)] = imgs; bus.img_tick[sl, :len(cams)] = tick
        bus.ctr[RENDER_GROUP] = 1 if eyes.group is not None else 2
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
