"""물리 → 렌더·관찰자·B의 공유 메모리(4.1절). 몸체 칸(slot)마다 자세·revision·깨어 있음, 개체 카메라 영상, 카운터."""
from multiprocessing import shared_memory
import numpy as np

# 카운터 번호
WRITTEN, TAKEN, RENDERED, STOP, RENDER_READY, SOUND_READY, SOUND_DONE, RENDER_GPU, E_BAD, E_CHECKED, TILE_REBUILDS, OBS_READY, OBS_FRAMES, RENDER_US, RENDER_FRAMES, RENDER_MAX_US, OBS_GPU, SENSE_SEQ, N_CTR = range(19)
RING = 8          # B 감각·명령 고리 칸 수: 지연 안에 밀린 묶음(최대 지연 제어 틱 + 1)보다 크다


class Bus:
    def __init__(self, n_slots, n_cams, res, name=None):
        self.n_slots, self.n_cams, self.res = n_slots, n_cams, res
        from ..i_interface.contract import SENSE, CMD
        sizes = [N_CTR * 8, n_slots * 7 * 4, n_slots * 4, n_slots, n_cams * res * res * 3, n_cams * 8, 2 * n_cams * 2 * 160 * 4,   # 소리 블록(작업 순서로 두 칸 고리)
                 RING * n_cams * SENSE.itemsize, RING * n_cams * CMD.itemsize, n_cams * 8]                                       # B 감각·명령 고리(A52), 개체별 마지막 명령 번호
        sizes = [-(-z // 8) * 8 for z in sizes]
        self.offs = np.concatenate([[0], np.cumsum(sizes)]).astype(int)
        if name is None:
            self.shm = shared_memory.SharedMemory(create=True, size=int(self.offs[-1])); self.owner = True
        else:
            self.shm = shared_memory.SharedMemory(name=name); self.owner = False
        b, o = self.shm.buf, self.offs
        self.ctr = np.ndarray((N_CTR,), np.int64, b, o[0])
        self.pose = np.ndarray((n_slots, 7), np.float32, b, o[1])
        self.rev = np.ndarray((n_slots,), np.uint32, b, o[2])
        self.active = np.ndarray((n_slots,), np.uint8, b, o[3])
        self.img = np.ndarray((n_cams, res, res, 3), np.uint8, b, o[4])
        self.img_tick = np.ndarray((n_cams,), np.int64, b, o[5])
        self.audio = np.ndarray((2, n_cams, 2, 160), np.float32, b, o[6])
        self.sense = np.ndarray((RING, n_cams), SENSE, b, o[7])
        self.cmd = np.ndarray((RING, n_cams), CMD, b, o[8])
        self.cmd_seq = np.ndarray((n_cams,), np.int64, b, o[9])
        if self.owner: self.ctr[:] = 0; self.ctr[[WRITTEN, TAKEN, RENDERED, SOUND_DONE, SENSE_SEQ]] = -1; self.img_tick[:] = -1; self.cmd_seq[:] = -1

    def args(self):
        return (self.n_slots, self.n_cams, self.res, self.shm.name)

    def close(self):
        for a in ('ctr', 'pose', 'rev', 'active', 'img', 'img_tick', 'audio', 'sense', 'cmd', 'cmd_seq'): delattr(self, a)
        self.shm.close()
        if self.owner: self.shm.unlink()
