"""C 쪽 파이썬 API(B_REQUIREMENTS BI5, ARCHITECTURE 15.5절). C 저장소는 이것만 쓴다:

    env = Env(seed=0, n_agents=2)          # A(물리·렌더·소리) 프로세스와 B 프로세스를 띄운다
    obs = env.reset()                      # (n,) contract_c.OBS
    obs = env.step(actions)                # actions: (n,) contract_c.ACT(contract_c.still(n)에서 시작해 채운다). 제어 틱 하나(10 ms)
    env.close()

- 결정론(BI4): 같은 시드·같은 행동 열이면 관측이 비트 같다. 행동은 관측 O_s에 대한 답 A_s이고, A는 40 ms 뒤에 적용한다(7.1절).
- 보상은 없다(BI5). 몸 안 신호(obs['body'])를 보상으로 쓸지는 C가 정한다.
shortcut: 저장·복원은 아직 없다(지연 안의 명령과 B 상태를 함께 담아야 한다: 다음 커밋). reset은 프로세스를 새로 띄운다.
  장면은 평지에 개체를 x축으로 3 m 간격으로 세운다(nature=True면 자연 세계)."""
import multiprocessing as mp
import time
import numpy as np
from .ring import CRing, OBS_SEQ, ACT_SEQ, STOP
from ..o_optics.bus import RING


def a_main(cfg, cring_args, conn):
    """A 프로세스: 세계를 만들고 러너(+ B 프로세스)를 돌린다. C가 멈추면 B가 끝나고 러너가 기다리다 멈춘다."""
    from ..w_world.world import World
    from ..w_world.runner import Runner
    w = World(seed=cfg['seed'], threads=cfg['threads'], nature=cfg['nature'], physio_rate=cfg['physio_rate'])
    for k in range(cfg['n_agents']): w.add_agent(3.0 * k, 0.0, 0.0)
    r = Runner(w, render=cfg['render'], sound=cfg['sound'], fake={}, b_body=dict(seed=cfg['seed'], spec=cfg['spec'], cring_args=cring_args))
    ring = CRing(*cring_args[:1], name=cring_args[1])
    try:
        while not ring.ctr[STOP] and not conn.poll(): r.control_tick()
    except RuntimeError:
        if not ring.ctr[STOP]: raise
    finally:
        r.close(); ring.close()


class Env:
    def __init__(self, seed=0, n_agents=1, spec='basic', render=True, sound=True, nature=False, physio_rate=1.0, threads=4, timeout=300.0):
        self.cfg = dict(seed=seed, n_agents=n_agents, spec=spec, render=render, sound=sound, nature=nature, physio_rate=physio_rate, threads=threads)
        self.timeout = timeout; self.n = n_agents; self.proc = None

    def _start(self):
        ctx = mp.get_context('spawn'); self.ring = CRing(self.n); self.conn, child = ctx.Pipe()
        self.proc = ctx.Process(target=a_main, args=(self.cfg, self.ring.args(), child)); self.proc.start(); self.seq = 0   # 데몬이 아니다: A가 렌더·소리·B 자식을 띄운다

    def _wait(self, s):
        t0 = time.perf_counter()
        while self.ring.ctr[OBS_SEQ] < s:
            if not self.proc.is_alive(): raise RuntimeError('A process died')
            if time.perf_counter() - t0 > self.timeout: raise TimeoutError('no observation')
            time.sleep(1e-4)
        return self.ring.obs[s % RING].copy()

    def reset(self):
        if self.proc is not None: self.close()
        self._start(); return self._wait(0)

    def step(self, actions):
        a = np.asarray(actions)
        if a.dtype != self.ring.act.dtype or a.shape != (self.n,): raise ValueError(f'actions: ({self.n},) contract_c.ACT')
        self.ring.act[self.seq % RING] = a; self.ring.ctr[ACT_SEQ] = self.seq; self.seq += 1
        return self._wait(self.seq)

    def close(self):
        if self.proc is None: return
        self.ring.ctr[STOP] = 1; self.conn.send('close'); self.proc.join(30)
        if self.proc.is_alive(): self.proc.terminate()
        self.ring.close(); self.proc = None
