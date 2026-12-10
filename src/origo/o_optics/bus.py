"""물리 → 렌더·관찰자·B의 공유 메모리(4.1절). 몸체 칸(slot)마다 자세·revision·깨어 있음, 개체 카메라 영상, 카운터."""
from multiprocessing import shared_memory
import numpy as np

# 카운터 번호
WRITTEN, TAKEN, RENDERED, STOP, RENDER_READY, SOUND_READY, SOUND_DONE, RENDER_GPU, E_BAD, E_CHECKED, TILE_REBUILDS, OBS_READY, OBS_FRAMES, RENDER_US, RENDER_FRAMES, RENDER_MAX_US, OBS_GPU, SENSE_SEQ, RENDER_GROUP, N_CTR = range(20)   # RENDER_GROUP: 쓰지 않는다(카메라 묶음을 뺐다, A114. 칸 번호를 지키려고 남긴다)
RING = 8          # B 감각·명령 고리 칸 수: 지연 안에 밀린 묶음(최대 지연 제어 틱 + 1)보다 크다
IMG_RING = 3      # 개체 영상 고리(프레임 번호 % 3): B는 한 프레임 앞 영상을 읽고(A57) 렌더는 그동안 다음 프레임을 쓴다
FRAME_TICKS = 16


class Bus:
    def __init__(self, n_slots, n_cams, res, name=None, spec='basic'):
        """n_cams: 개체 수(이름은 카메라가 개체마다 하나였던 때부터). spec: 감각 사양(B BD2). '사람'이면 개체마다 카메라 넷(eyes), 소리 블록 320샘플(32 kHz)."""
        self.n_slots, self.n_cams, self.res, self.spec = n_slots, n_cams, res, spec
        self.eyes, self.block = (4, 320) if spec == 'human' else (1, 160)
        from ..i_interface.contract import sense_dtype, CMD
        SENSE = sense_dtype(spec); nc = n_cams * self.eyes
        sizes = [N_CTR * 8, n_slots * 7 * 4, n_slots * 4, n_slots, IMG_RING * nc * res * res * 3, IMG_RING * nc * 8, 2 * n_cams * 2 * self.block * 4,   # 소리 블록(작업 순서로 두 칸 고리)
                 RING * n_cams * SENSE.itemsize, RING * n_cams * CMD.itemsize, n_cams * 8, n_cams * 4, n_cams * 4]   # 끝: 개체 고개 숙임, 고개 좌우(A125)                                       # B 감각·명령 고리(A52), 개체별 마지막 명령 번호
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
        self.img = np.ndarray((IMG_RING, nc, res, res, 3), np.uint8, b, o[4])          # 카메라 번호 = 개체 × eyes + 눈
        self.img_tick = np.ndarray((IMG_RING, nc), np.int64, b, o[5])
        self.audio = np.ndarray((2, n_cams, 2, self.block), np.float32, b, o[6])
        self.sense = np.ndarray((RING, n_cams), SENSE, b, o[7])
        self.cmd = np.ndarray((RING, n_cams), CMD, b, o[8])
        self.cmd_seq = np.ndarray((n_cams,), np.int64, b, o[9])
        self.gaze = np.ndarray((n_cams,), np.float32, b, o[10])
        self.gaze_yaw = np.ndarray((n_cams,), np.float32, b, o[11])
        if self.owner: self.ctr[:] = 0; self.ctr[[WRITTEN, TAKEN, RENDERED, SOUND_DONE, SENSE_SEQ]] = -1; self.img_tick[:] = -1; self.cmd_seq[:] = -1

    @staticmethod
    def img_slot(tick): return (int(tick) // FRAME_TICKS) % IMG_RING

    def latest(self, k):
        """개체 k의 가장 최근 영상(시험·관찰용)."""
        c = k * self.eyes; return self.img[int(np.argmax(self.img_tick[:, c])), c]

    def args(self):
        return (self.n_slots, self.n_cams, self.res, self.shm.name, self.spec)

    def close(self):
        for a in ('ctr', 'pose', 'rev', 'active', 'img', 'img_tick', 'audio', 'sense', 'cmd', 'cmd_seq', 'gaze', 'gaze_yaw'): delattr(self, a)
        self.shm.close()
        if self.owner: self.shm.unlink()
