"""C 쪽 파이썬 API(B_REQUIREMENTS BI5, ARCHITECTURE 15.5절). C 저장소는 이것만 쓴다:

    env = Env(seed=0, n_agents=2)          # A(물리·렌더·소리) 프로세스와 B 프로세스를 띄운다
    obs = env.reset()                      # (n,) contract_c.OBS
    obs = env.step(actions)                # actions: (n,) contract_c.ACT(contract_c.still(n)에서 시작해 채운다). 제어 틱 하나(10 ms)
    env.close()

- 결정론(BI4): 같은 시드·같은 행동 열이면 관측이 비트 같다. 행동은 관측 O_s에 대한 답 A_s이고, A는 40 ms 뒤에 적용한다(7.1절).
- 보상은 없다(BI5). 몸 안 신호(obs['body'])를 보상으로 쓸지는 C가 정한다.
- 저장·복원(BI5): blob = env.save()는 그 시점의 스냅숏(세계 + 지연 안의 감각·명령 + B 상태 + 지금 관측)과 행동 열을 담는다.
  env.restore(blob)은 프로세스를 새로 띄워 스냅숏에서 이어 간다(돈 길이와 상관없이 몇 초). 행동 열만 있는 옛 blob(version 1)은 다시 돌린다.
- 기록(BI6): 설정 + 행동 열이면 어느 시점이든 다시 만든다. env.record(path) / Env.replay(path). reset은 프로세스를 새로 띄운다.
  장면은 평지에 개체를 x축으로 3 m 간격으로 세운다(nature=True면 자연 세계).
- 화면(view): Env(..., view=8000)이면 http://127.0.0.1:8000/ 에서 C가 조종하는 사람을 본다(자유 시점·따라가기·개체 눈). 화면을 켜면 세계가 벽시계를 따른다
  (기본 1배, 화면에서 정지·배속. C가 느리면 그만큼 느려진다). 관측은 화면이 없을 때와 같고, 화면에서는 세계를 바꾸지 못한다(저장·복원·찌르기 없음).
  env.show({이름: 값})은 화면 오른쪽 'C' 패널에 보인다(학습 횟수·하는 일 등, C가 정한다). 화면 정지 중에는 step·save가 기다린다(시간 제한 없음)."""
import multiprocessing as mp
import time
import numpy as np
from .ring import CRing, OBS_SEQ, ACT_SEQ, STOP
from ..o_optics.bus import RING


def a_main(cfg, cring_args, conn, snap=None, view=None):
    """A 프로세스: 세계를 만들고(snap이 있으면 스냅숏에서) 러너(+ B 프로세스)를 돌린다. C가 멈추면 B가 끝나고 러너가 기다리다 멈춘다.
    ('save', s)를 받으면 물리가 명령 s를 기다릴 때(잠금 걸음 쉼) 스냅숏을 돌려준다."""
    from ..w_world.world import World
    from ..w_world.runner import Runner
    if snap is None:
        w = World(seed=cfg['seed'], threads=cfg['threads'], nature=cfg['nature'], physio_rate=cfg['physio_rate'], birth=cfg.get('birth', 0), predators=cfg.get('predators', 0), head_turn=cfg.get('head_turn', False))
        for k in range(cfg['n_agents']): w.add_agent(3.0 * k, 0.0, 0.0)
    else: w = World.restore(snap['world'], cfg['threads'])
    bb = dict(seed=cfg['seed'], spec=cfg['spec'], cring_args=cring_args, resume=snap['b'] if snap else None)
    obs = None if view is None else dict(mode='offscreen', stream=view, title=f'C 조종 · 시드 {cfg["seed"]}')
    r = Runner(w, render=cfg['render'], sound=cfg['sound'], fake={}, b_body=bb, observer=obs, agent_slots=cfg['n_agents'])   # 칸 수 = 사람 수(죽어도 칸은 남는다)
    if snap is not None: r.load_snapshot(snap)
    ring = CRing(cring_args[0], name=cring_args[1], spec=cring_args[2]); msgs = []; shown = {}
    r.view_only = True; r.status_extra = lambda: dict(rec=shown, rec_title='C')
    def poll():
        while conn.poll():
            m = conn.recv()
            if m[0] == 'show': shown.clear(); shown.update(m[1])
            else: msgs.append(m)
    def idle(q):
        poll()
        for m in [m for m in msgs if m[0] in ('save', 'people') and m[1] == q]: msgs.remove(m); conn.send(r.snapshot() if m[0] == 'save' else roster(r.w))
    r.idle = idle
    try:
        while not ring.ctr[STOP] and 'close' not in msgs:
            if view is not None and not r.pace(): poll(); continue   # 화면: 벽시계·정지·배속을 따른다
            r.control_tick(); poll()
    except RuntimeError:
        if not ring.ctr[STOP]: raise
    finally:
        r.close(); ring.close()


def roster(w):
    """사람 표(A135): 사람마다 번호·칸·들어온 틱·죽은 틱·부모(사람 번호). 자리 좌표·사체 물체는 정답이라 뺀다."""
    return [dict(person=i, seat=p['seat'], born=p['born'], died=p['died'], parents=p['parents']) for i, p in enumerate(w.people)]


class Env:
    def __init__(self, seed=0, n_agents=1, spec='basic', render=True, sound=True, nature=False, physio_rate=2.0, threads=4, timeout=300.0, view=None, birth=0, predators=0, head_turn=False):
        """view: 화면 [HOST:]PORT(정수 PORT면 127.0.0.1). 설정(cfg)에 넣지 않는다: 화면은 관측을 바꾸지 않아 기록·복원에 상관없다.
        birth: 태어나기(A135) 0 끔, 1 보충(죽은 사람이 사체가 되고 60초 뒤 그 사람의 처음 자리에서 어른 한 명이 들어와 같은 칸을 쓴다).
        head_turn: 고개 좌우(gaze_yaw) 켜기(A144, 기본 꺼짐: 꺼지면 명령이 0으로 걸리고 입·눈·귀가 몸통 앞에 있다).
        칸의 살아 있음(obs['body'][:, 7])이 0 → 1로 바뀌면 그 칸에 새 사람이 들어온 것이다. 누가 누구인지는 env.people()."""
        self.cfg = dict(seed=seed, n_agents=n_agents, spec=spec, render=render, sound=sound, nature=nature, physio_rate=physio_rate, threads=threads, birth=birth, predators=predators, head_turn=head_turn)
        if view is not None:
            host, _, port = str(view).rpartition(':'); view = (host or '127.0.0.1', int(port))
        self.view = view; self.timeout = None if view else timeout; self.n = n_agents; self.proc = None; self.actions = []

    def _start(self, snap=None):
        ctx = mp.get_context('spawn'); self.ring = CRing(self.n, spec=self.cfg['spec']); self.conn, child = ctx.Pipe()
        self.proc = ctx.Process(target=a_main, args=(self.cfg, self.ring.args(), child, snap, self.view)); self.proc.start(); child.close(); self.seq = 0 if snap is None else snap['b']['seq']   # 데몬이 아니다: A가 렌더·소리·B 자식을 띄운다

    def _wait(self, s):
        t0 = time.perf_counter()
        while self.ring.ctr[OBS_SEQ] < s:
            if not self.proc.is_alive(): raise RuntimeError('A process died')
            if self.timeout and time.perf_counter() - t0 > self.timeout: raise TimeoutError('no observation')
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

    def _ask(self, kind):
        """A 프로세스에 묻는다: 물리가 다음 행동(지금 self.seq)을 기다리는 때의 답."""
        try:
            self.conn.send((kind, self.seq)); t0 = time.perf_counter()
            while not self.conn.poll(0.01):
                if not self.proc.is_alive(): raise RuntimeError('A process died')
                if self.timeout and time.perf_counter() - t0 > self.timeout: raise TimeoutError(f'no {kind} answer')
            return self.conn.recv()
        except (EOFError, BrokenPipeError): raise RuntimeError('A process died') from None

    def people(self):
        """사람 표(A135, C 학습용, 관측 밖): [dict(person 번호(다시 쓰지 않음), seat 칸, born·died 틱(산 사람 died None), parents 사람 번호 묶음)].
        가중치를 새 사람에게 어떻게 줄지(새로·복사·물려주기)는 C가 정한다. 죽은 이유는 없다(정답)."""
        return self._ask('people')

    def save(self):
        """지금 시점(행동을 보내기 전): 설정, 행동 열(관측 0부터 지금까지), A·B 스냅숏."""
        snap = self._ask('save')
        return dict(version=2, cfg=dict(self.cfg), actions=np.array(self.actions, dtype=self.ring.act.dtype).reshape(-1, self.n), snap=snap)

    def restore(self, blob):
        """저장한 시점으로. 반환: 그 시점의 관측. 스냅숏이 없는 옛 blob은 새로 띄워 행동 열을 다시 돌린다."""
        if dict(blob['cfg'], birth=blob['cfg'].get('birth', 0), predators=blob['cfg'].get('predators', 0)) != self.cfg: raise ValueError('restore: different config')   # birth 없는 옛 blob은 끔
        if blob.get('snap') is None:
            obs = self.reset()
            for a in blob['actions']: obs = self.step(a)
            return obs
        if self.proc is not None: self.close()
        self._start(blob['snap']); self.actions = list(blob['actions']); return self._wait(self.seq)

    def show(self, d):
        """화면 'C' 패널에 보일 값(dict). 수는 소수 넷째 자리, 글은 40자까지. 화면이 없으면 아무것도 하지 않는다."""
        if self.view is None or self.proc is None: return
        def f(v):
            if isinstance(v, (bool, np.bool_)): return bool(v)
            if isinstance(v, (int, np.integer)): return int(v)
            if isinstance(v, (float, np.floating)): return round(float(v), 4)
            return str(v)[:40]
        self.conn.send(('show', {str(k): f(v) for k, v in d.items()}))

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
        self.ring.ctr[STOP] = 1
        try: self.conn.send('close')
        except (BrokenPipeError, OSError): pass                # A가 이미 죽었다: 정리만 한다
        self.proc.join(30)
        if self.proc.is_alive(): self.proc.terminate()
        self.ring.close(); self.proc = None
