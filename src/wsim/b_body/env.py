"""C 쪽 파이썬 API(B_REQUIREMENTS BI5, ARCHITECTURE 15.5절). C 저장소는 이것만 쓴다:

    env = Env(seed=0, n_agents=2)          # A(물리·렌더·소리) 프로세스와 B 프로세스를 띄운다
    obs = env.reset()                      # (n,) contract_c.OBS
    obs = env.step(actions)                # actions: (n,) contract_c.ACT(contract_c.still(n)에서 시작해 채운다). 제어 틱 하나(10 ms)
    env.close()

- 결정론(BI4): 같은 시드·같은 행동 열이면 관측이 비트 같다. 행동은 관측 O_s에 대한 답 A_s이고, A는 40 ms 뒤에 적용한다(7.1절).
- 보상은 없다(BI5). 몸 안 신호(obs['body'])를 보상으로 쓸지는 C가 정한다.
- 저장·복원(BI5)과 기록(BI6)은 같은 것이다: 세계·B가 결정론이라 설정 + 지금까지의 행동 열이면 어느 시점이든 다시 만든다.
  blob = env.save(); env.restore(blob)(새로 띄워 행동 열을 다시 돌린다), env.record(path) / Env.replay(path).
shortcut: 복원 시간이 지금까지 돈 길이에 비례한다(4배속이면 모의 1시간에 약 15분). 긴 실행이 필요해지면 세계 스냅숏 + B 상태 + 지연 안 명령을
  함께 담는 방식으로 올린다. reset은 프로세스를 새로 띄운다.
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
    ring = CRing(cring_args[0], name=cring_args[1], spec=cring_args[2])
    try:
        while not ring.ctr[STOP] and not conn.poll(): r.control_tick()
    except RuntimeError:
        if not ring.ctr[STOP]: raise
    finally:
        r.close(); ring.close()


class Env:
    def __init__(self, seed=0, n_agents=1, spec='basic', render=True, sound=True, nature=False, physio_rate=1.0, threads=4, timeout=300.0):
        self.cfg = dict(seed=seed, n_agents=n_agents, spec=spec, render=render, sound=sound, nature=nature, physio_rate=physio_rate, threads=threads)
        self.timeout = timeout; self.n = n_agents; self.proc = None; self.actions = []

    def _start(self):
        ctx = mp.get_context('spawn'); self.ring = CRing(self.n, spec=self.cfg['spec']); self.conn, child = ctx.Pipe()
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
        self._start(); self.actions = []; return self._wait(0)

    def step(self, actions):
        a = np.asarray(actions)
        if a.dtype != self.ring.act.dtype or a.shape != (self.n,): raise ValueError(f'actions: ({self.n},) contract_c.ACT')
        self.actions.append(a.copy()); self.ring.act[self.seq % RING] = a; self.ring.ctr[ACT_SEQ] = self.seq; self.seq += 1
        return self._wait(self.seq)

    def save(self):
        """지금 시점: 설정과 행동 열(관측 0부터 지금까지)."""
        return dict(version=1, cfg=dict(self.cfg), actions=np.array(self.actions, dtype=self.ring.act.dtype).reshape(-1, self.n))

    def restore(self, blob):
        """저장한 시점으로: 새로 띄워 행동 열을 다시 돌린다. 반환: 그 시점의 관측."""
        if blob['cfg'] != {k: v for k, v in self.cfg.items()}: raise ValueError('restore: different config')
        obs = self.reset()
        for a in blob['actions']: obs = self.step(a)
        return obs

    def record(self, path):
        b = self.save(); np.savez(path, actions=b['actions'], cfg=np.array(repr(b['cfg'])))

    @classmethod
    def replay(cls, path, **kw):
        """기록 파일로 Env를 만들어 그 끝까지 돌린다. 반환: (env, 관측 열)."""
        import ast
        d = np.load(path); cfg = ast.literal_eval(str(d['cfg'])); env = cls(**cfg, **kw); obs = [env.reset()]
        for a in d['actions']: obs.append(env.step(a))
        return env, obs

    def close(self):
        if self.proc is None: return
        self.ring.ctr[STOP] = 1; self.conn.send('close'); self.proc.join(30)
        if self.proc.is_alive(): self.proc.terminate()
        self.ring.close(); self.proc = None
