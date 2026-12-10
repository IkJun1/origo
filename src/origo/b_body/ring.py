"""B↔C 고리(ARCHITECTURE 15.5절): 공유 메모리 하나에 관측 [RING, n]과 행동 [RING, n]을 묶음 번호 칸으로 둔다(A52와 같은 8칸 고리).
B가 관측 O_s를 쓰고 OBS_SEQ = s로 올린다. C가 행동 A_s를 같은 칸에 쓰고 ACT_SEQ = s로 올린다."""
from multiprocessing import shared_memory
import numpy as np
from .contract_c import ACT, obs_dtype
from ..o_optics.bus import RING

OBS_SEQ, ACT_SEQ, STOP, N_CTR = 0, 1, 2, 4


class CRing:
    def __init__(self, n, name=None, spec='basic'):
        OBS = obs_dtype(spec); self.n, self.spec = n, spec; sizes = [N_CTR * 8, RING * n * OBS.itemsize, RING * n * ACT.itemsize]; sizes = [-(-z // 8) * 8 for z in sizes]
        offs = np.concatenate([[0], np.cumsum(sizes)]).astype(int)
        self.owner = name is None
        self.shm = shared_memory.SharedMemory(create=True, size=int(offs[-1])) if self.owner else shared_memory.SharedMemory(name=name)
        b = self.shm.buf
        self.ctr = np.ndarray((N_CTR,), np.int64, b, offs[0]); self.obs = np.ndarray((RING, n), OBS, b, offs[1]); self.act = np.ndarray((RING, n), ACT, b, offs[2])
        if self.owner: self.ctr[:] = -1; self.ctr[STOP] = 0

    def args(self): return (self.n, self.shm.name, self.spec)

    def close(self):
        for a in ('ctr', 'obs', 'act'): delattr(self, a)
        self.shm.close()
        if self.owner: self.shm.unlink()
