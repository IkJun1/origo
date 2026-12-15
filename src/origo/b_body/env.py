"""C 쪽 파이썬 API(B_REQUIREMENTS BI5, ARCHITECTURE 15.5절). C 저장소는 이것만 쓴다:

    env = Env(seed=0, n_agents=2)          # A(물리·렌더·소리) 프로세스와 B 프로세스를 띄운다
    obs = env.reset()                      # (n,) contract_c.OBS
    obs = env.step(actions)                # actions: (n,) contract_c.ACT(contract_c.still(n)에서 시작해 채운다). 제어 틱 하나(10 ms)
    env.close()

- 결정론(BI4): 같은 시드·같은 행동 열이면 관측이 비트 같다. 행동은 관측 O_s에 대한 답 A_s이고, A는 40 ms 뒤에 적용한다(7.1절).
- 보상은 없다(BI5). 몸 안 신호(obs['body'])를 보상으로 쓸지는 C가 정한다.
- 저장·복원(BI5): blob = env.save()는 그 시점의 스냅숏(세계 + 지연 안의 감각·명령 + B 상태 + 지금 관측)과 행동 열을 담는다.
  env.restore(blob)은 프로세스 안에서 스냅숏으로 되돌린다(A147, 수십 ms. 프로세스가 없으면 새로 띄운다). 행동 열만 있는 옛 blob(version 1)은 다시 돌린다.
- 기록(BI6): 설정 + 행동 열이면 어느 시점이든 다시 만든다. env.record(path) / Env.replay(path). 처음 reset만 프로세스를 띄운다.
  장면은 평지에 개체를 x축으로 3 m 간격으로 세운다(nature=True면 자연 세계). scene·body로 먹을 것·물과 시작 몸을 정한다(build_world).
- 화면(view): Env(..., view=8000)이면 http://127.0.0.1:8000/ 에서 C가 조종하는 사람을 본다(자유 시점·따라가기·개체 눈). 화면을 켜면 세계가 벽시계를 따른다
  (기본 1배, 화면에서 정지·배속. C가 느리면 그만큼 느려진다). 관측은 화면이 없을 때와 같고, 화면에서는 세계를 바꾸지 못한다(저장·복원·찌르기 없음).
  env.show({이름: 값})은 화면 오른쪽 'C' 패널에 보인다(학습 횟수·하는 일 등, C가 정한다). 화면 정지 중에는 step·save가 기다린다(시간 제한 없음)."""
import multiprocessing as mp
import time
import numpy as np
from .ring import CRing, OBS_SEQ, ACT_SEQ, STOP
from ..o_optics.bus import RING


class Reload(Exception):
    """A 프로세스 안 되돌리기가 끝났다: 옛 세계의 제어 틱을 버린다."""


def a_main(cfg, cring_args, conn, snap=None, view=None):
    """A 프로세스: 세계를 만들고(snap이 있으면 스냅숏에서) 러너(+ B 프로세스)를 돌린다. C가 멈추면 B가 끝나고 러너가 기다리다 멈춘다.
    ('save', s)를 받으면 물리가 명령 s를 기다릴 때(잠금 걸음 쉼) 스냅숏을 돌려준다."""
    from ..w_world.world import World
    from ..w_world.runner import Runner
    w = build_world(cfg) if snap is None else World.restore(snap['world'], cfg['threads'])
    bb = dict(seed=cfg['seed'], spec=cfg['spec'], cring_args=cring_args, resume=snap['b'] if snap else None)
    obs = None if view is None else dict(mode='offscreen', stream=view, title=f'C 조종 · 시드 {cfg["seed"]}')
    r = Runner(w, render=cfg['render'], sound=cfg['sound'], fake={}, b_body=bb, observer=obs, agent_slots=cfg['n_agents'])   # 칸 수 = 사람 수(죽어도 칸은 남는다)
    if snap is not None: r.load_snapshot(snap)
    ring = CRing(cring_args[0], name=cring_args[1], spec=cring_args[2]); msgs = []; shown = {}; per = {}
    r.view_only = True; r.status_extra = lambda: dict(rec=shown, rec_title='C', agent_rec=per)
    def poll():
        while conn.poll():
            m = conn.recv()
            if m[0] == 'show' and len(m) > 2 and m[2] is not None: per[str(m[2])] = m[1]   # 개체별 C 값(개체 카드)
            elif m[0] == 'show': shown.clear(); shown.update(m[1])
            else: msgs.append(m)
    def idle(q):
        poll()
        for m in [m for m in msgs if m[0] in ('save', 'people') and m[1] == q]: msgs.remove(m); conn.send(r.snapshot() if m[0] == 'save' else roster(r.w))
        for m in [m for m in msgs if m[0] == 'load' and m[1] == q]: msgs.remove(m); r.reload(m[2]); raise Reload   # 지금 제어 틱은 옛 세계의 것
    r.idle = idle
    try:
        while not ring.ctr[STOP] and 'close' not in msgs:
            if view is not None and not r.pace(): poll(); continue   # 화면: 벽시계·정지·배속을 따른다
            try: r.control_tick()
            except Reload: pass
            poll()
    except RuntimeError:
        if not ring.ctr[STOP]: raise
    finally:
        r.close(); ring.close()


FOOD = dict(meat='flesh', cooked_meat='cooked_flesh')
MEAT_HALF = (0.05, 0.03, 0.02)          # 고기 덩이 10 × 6 × 4 cm(약 250 g): 한 손에 쥔다
BOWL = dict(a=0.18, H=0.09, t=0.008, water=1.0)   # 물그릇(EXP06 그릇 꼴), 물 kg
POND_DEPTH, POND_LEVEL = 0.3, 0.05      # 웅덩이: 땅을 0.3 m 파고 둘레 땅보다 5 cm 낮게 채운다
SCENE_KEYS = {'kind', 'n', 'around', 'at', 'r', 'ang', 'size'}
BODY_KEYS = {'hunger', 'thirst', 'temp', 'sleepy'}


def scene_kinds():
    from ..i_interface.sandbox import KINDS
    return (*FOOD, 'bowl', 'pond', 'hare_tame', *[k for k in KINDS if k != 'person'])   # hare_tame: 덜 겁먹는 토끼(EXP07의 SPECIES['hare'], 0.8 m 안에서만 달아남, A164)


def check_setup(scene, body, n):
    """장면·시작 몸 설정을 프로세스를 띄우기 전에 본다(ValueError)."""
    from . import physiology as P
    for it in scene:
        if not isinstance(it, dict) or it.get('kind') not in scene_kinds(): raise ValueError(f'scene: kind must be one of {scene_kinds()}: {it!r}')
        if set(it) - SCENE_KEYS: raise ValueError(f'scene: unknown keys {sorted(set(it) - SCENE_KEYS)}')
        if not 0 <= it.get('around', 0) < n: raise ValueError(f'scene: around must be a person 0..{n - 1}')
        if int(it.get('n', 1)) < 0 or float(it.get('size', 1.0)) <= 0: raise ValueError('scene: n >= 0 and size > 0')
    bodies = body if isinstance(body, (list, tuple)) else [body or {}] * n
    if len(bodies) != n: raise ValueError(f'body: one dict per person ({n})')
    h0 = 1 - P.GLY_MAX / (P.GUT_FULL + P.GLY_MAX)
    for d in bodies:
        d = d or {}
        if set(d) - BODY_KEYS: raise ValueError(f'body: unknown keys {sorted(set(d) - BODY_KEYS)} (known {sorted(BODY_KEYS)})')
        if not h0 - 1e-9 <= d.get('hunger', h0) <= 1: raise ValueError(f'body: hunger {h0:.2f}..1 (below {h0:.2f} needs food in the stomach)')
        if not 0 <= d.get('thirst', 0) <= 1 or not 0 <= d.get('sleepy', 0) <= 1: raise ValueError('body: thirst and sleepy 0..1')
        if not P.K0 + 30 <= d.get('temp', P.T_SET) <= P.K0 + 42: raise ValueError('body: temp in K, 30..42 °C')


def pond_cells(x, y, R):
    """웅덩이 칸(물 격자 1 m, 정수 좌표에 맞춘다): 가운데가 (x, y)에서 R 안인 칸들과 (x, y)가 든 칸. [(칸 x0, 칸 y0)]."""
    i0, j0 = int(np.floor(x)), int(np.floor(y)); n = int(np.ceil(R)) + 1
    cells = {(i0, j0)} | {(i, j) for i in range(i0 - n, i0 + n + 1) for j in range(j0 - n, j0 + n + 1) if np.hypot(i + 0.5 - x, j + 0.5 - y) <= R}
    return sorted(cells)


def _spots(cfg):
    """장면 항목마다 놓을 자리 [(종류, x, y, yaw, size)]. 시드에서 정해진다. 사람 처음 자리에서 0.4 m(웅덩이는 칸 네모에서 0.3 m) 안이면 다시 뽑는다."""
    rng = np.random.default_rng([cfg['seed'], 146]); homes = [(3.0 * k, 0.0, 0.0) for k in range(cfg['n_agents'])]; out = []
    pick = lambda v: float(rng.uniform(*v)) if np.ndim(v) else float(v)
    for it in cfg.get('scene') or ():
        kind, size = it['kind'], float(it.get('size', 1.0))
        for _ in range(int(it.get('n', 1))):
            for _try in range(100):
                cx, cy, yaw = (*it['at'], 0.0) if 'at' in it else homes[it.get('around', 0)]
                r = pick(it.get('r', 0.0 if 'at' in it else (0.6, 1.5))); a = yaw + pick(it.get('ang', (-np.pi, np.pi)))
                x, y = cx + r * np.cos(a), cy + r * np.sin(a)
                if kind != 'pond':
                    if min(np.hypot(x - hx, y - hy) for hx, hy, _ in homes) >= 0.4: break
                    continue
                cells = pond_cells(x, y, size)                       # 칸 네모까지의 거리
                if min(np.hypot(max(c0 - hx, 0, hx - c0 - 1), max(c1 - hy, 0, hy - c1 - 1)) for c0, c1 in cells for hx, hy, _ in homes) >= 0.3: break
            else: raise ValueError(f'scene: no room for {kind} away from every person')
            out.append((kind, x, y, a, cells if kind == 'pond' else None))
    return out


def build_world(cfg):
    """Env의 세계(A146): 사람을 x축 3 m 간격으로 세우고(yaw 0, +x를 본다), scene 항목을 놓고, 시작 몸(body)을 건다. 관측에는 아무것도 더하지 않는다.
    scene 항목 dict: kind(scene_kinds()), n(개수, 1), around(사람 번호, 0) 또는 at((x, y) 세계 좌표), r(거리 m, 수 또는 (최소, 최대) 고르게,
      around면 (0.6, 1.5), at이면 0), ang(사람이 보는 쪽에서 + 왼쪽 rad, 수 또는 범위, (−π, π)), size(웅덩이 반지름 m, 1).
      meat·cooked_meat: 고기 덩이 약 250 g. hare: 야생 토끼(6 m 안이면 달아남), hare_tame: 덜 겁먹는 토끼(0.8 m, 집 둘레 1.5 m, A164). bowl: 물 1 kg 든 나무 그릇. pond: 깊이 0.3 m로 판 웅덩이(물가에서 쪼그려 마신다). 물 격자(1 m 칸, 정수 좌표)를 따른다: 가운데가 size 안인 칸들(pond_cells), 사람 처음 자리에서 0.3 m 넘게 떨어진다.
      그 밖(돌·부싯돌·막대·나무·토끼·사슴 등)은 놀이터 놓기와 같다.
    body: dict 하나(모두) 또는 사람마다 dict 목록. hunger(0.32~1: 0.32 = 글리코겐 가득·위 빔, 기본), thirst(0~1, 1 = 몸무게 7 % 물 잃음),
      temp(K), sleepy(0~1). 보충으로 들어오는 사람(birth)은 기본 몸이다."""
    from ..w_world.world import World
    from ..w_world import terrain
    from ..i_interface.sandbox import put
    from . import physiology as P
    spots = _spots(cfg); ponds = [s for s in spots if s[0] == 'pond']; H = None
    if ponds:                                                    # 웅덩이는 땅을 판다(세계를 만들 때 지형으로: 스냅숏에 들어간다)
        from ..w_world.nature import stream_segments
        xs, H = terrain.generate(cfg['seed'], streams=stream_segments(cfg['seed']) if cfg['nature'] else None, relief=bool(cfg['nature']))
        X, Y = np.meshgrid(xs, xs); levels = []                 # 원점 청크(Env는 detail_chunk (0, 0)): 창 좌표 = 세계 좌표
        for _, x, y, _, cells in ponds:
            g = float(H[np.unravel_index(np.argmin(np.hypot(X - x, Y - y)), H.shape)])
            for c0, c1 in cells:                                 # 칸 네모(테두리 포함)의 지형 점을 판다: 물 칸 바닥(칸 가운데 점)과 충돌 지형이 같다
                m = (X >= c0 - 1e-6) & (X <= c0 + 1 + 1e-6) & (Y >= c1 - 1e-6) & (Y <= c1 + 1 + 1e-6); H = np.where(m, np.minimum(H, g - POND_DEPTH), H)
            levels.append(g - POND_LEVEL)
    w = World(seed=cfg['seed'], threads=cfg['threads'], nature=cfg['nature'], physio_rate=cfg['physio_rate'], birth=cfg.get('birth', 0),
              predators=cfg.get('predators', 0), head_turn=cfg.get('head_turn', False), heights=H)
    for k in range(cfg['n_agents']): w.add_agent(3.0 * k, 0.0, 0.0)
    for kind, x, y, a, R in spots:
        g = w.ground(x, y); q = [np.cos(a / 2), 0, 0, np.sin(a / 2)]
        if kind in FOOD: w.add_object(FOOD[kind], 'box', MEAT_HALF, [x, y, g + MEAT_HALF[2] + 0.002], q=q)
        elif kind == 'bowl':
            from ..experiments.common import box_bowl
            parts, inner = box_bowl(BOWL['a'], BOWL['H'], BOWL['t']); o = w.add_object('wood', 'compound', parts, [x, y, g + 0.0005], q=q)
            w.water.containers.add(o, inner); w.water.containers.pour_in(o, BOWL['water'], ('external', 'world'))
        elif kind == 'hare_tame': w.animals.add('hare', [x, y, g], a)
        elif kind != 'pond': put(w, kind, x, y, a)
    if ponds:
        s = w.water.surf; assert s.cell == 1.0 and np.all(s.o == np.round(s.o)), 'pond_cells assumes a 1 m water grid on integer coordinates'
        for (_, _, _, _, cells), lv in zip(ponds, levels):
            m = np.zeros_like(s.h, bool)
            for c0, c1 in cells: m[int(c1 - s.o[1]), int(c0 - s.o[0])] = True
            w.water.fill(lv, mask=m)
    body = cfg.get('body'); ph = w.physio
    for k, d in enumerate(body if isinstance(body, (list, tuple)) else [body or {}] * cfg['n_agents']):
        d = d or {}
        if 'hunger' in d: ph.gly[k] = (1 - d['hunger']) * (P.GUT_FULL + P.GLY_MAX)
        if 'thirst' in d: w.ledger.transfer(P.water_acc(k), ('external', 'world'), d['thirst'] * P.WEAK * P.MASS)
        if 'temp' in d: ph.T[k] = d['temp']
        if 'sleepy' in d: ph.S[k] = d['sleepy']
    ph.sig = ph.signals()
    return w


def roster(w):
    """사람 표(A135): 사람마다 번호·칸·들어온 틱·죽은 틱·부모(사람 번호). 자리 좌표·사체 물체는 정답이라 뺀다."""
    return [dict(person=i, seat=p['seat'], born=p['born'], died=p['died'], parents=p['parents']) for i, p in enumerate(w.people)]


class Env:
    def __init__(self, seed=0, n_agents=1, spec='basic', render=True, sound=True, nature=False, physio_rate=2.0, threads=4, timeout=300.0, view=None, birth=0, predators=0, head_turn=False, scene=None, body=None):
        """physio_rate: 생활 시계 배율(A140). 몸·하늘·식물·부패·동물이 함께 따른다. 1~3을 쓴다: 행동(걷기·씹기·일)은 물리 시간을 써서 배율이 4를 넘으면
        생활 하루에 하루치 일이 들어가지 않고, 열 내기·잃기는 물리 그대로라 체온 균형도 어긋난다. 신호마다 따로 정하는 배율은 두지 않는다(한 생활 시계가 깨진다).
        드문 몸 신호 보상은 시작 몸(body: 배고픈 채로 음식 곁에서)으로 줄인다.
        scene·body: 처음 장면과 시작 몸(A146, build_world). 세계를 만들 때만 쓰고 관측에는 아무것도 더하지 않는다. reset마다 같은 장면이다(다른 장면은 다른 seed).
        view: 화면 [HOST:]PORT(정수 PORT면 127.0.0.1). 설정(cfg)에 넣지 않는다: 화면은 관측을 바꾸지 않아 기록·복원에 상관없다.
        birth: 태어나기(A135) 0 끔, 1 보충(죽은 사람이 사체가 되고 60초 뒤 그 사람의 처음 자리에서 어른 한 명이 들어와 같은 칸을 쓴다).
        head_turn: 고개 좌우(gaze_yaw) 켜기(A144, 기본 꺼짐: 꺼지면 명령이 0으로 걸리고 입·눈·귀가 몸통 앞에 있다).
        칸의 살아 있음(obs['body'][:, 7])이 0 → 1로 바뀌면 그 칸에 새 사람이 들어온 것이다. 누가 누구인지는 env.people()."""
        self.cfg = dict(seed=seed, n_agents=n_agents, spec=spec, render=render, sound=sound, nature=nature, physio_rate=physio_rate, threads=threads, birth=birth, predators=predators, head_turn=head_turn,
                        scene=[dict(it) for it in scene or ()], body=body)
        check_setup(self.cfg['scene'], body, n_agents)
        if view is not None:
            host, _, port = str(view).rpartition(':'); view = (host or '127.0.0.1', int(port))
        self.view = view; self.timeout = None if view else timeout; self.n = n_agents; self.proc = None; self.actions = []; self._blob0 = None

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
        """처음 관측. 처음에는 프로세스를 띄우고 묶음 0의 스냅숏을 둔다. 그 뒤 reset은 프로세스 안에서 그 스냅숏으로 되돌린다(A147, 새로 띄운 것과 관측이 비트 같다)."""
        if self.proc is not None and self.proc.is_alive() and self._blob0 is not None: return self._load(self._blob0)
        if self.proc is not None: self.close()
        self._start(); self.actions = []; o = self._wait(0); self._blob0 = self.save(); return o

    def _load(self, blob):
        """A·B 프로세스 안에서 blob 시점으로(A147). B가 불러온 관측을 낼 때까지 기다린다."""
        self.ring.ctr[ACT_SEQ] = -1; self.ring.ctr[OBS_SEQ] = -1          # B가 옛 묶음 행동을 읽지 않고, 옛 관측을 새 것으로 보지 않게
        try: self.conn.send(('load', self.seq, blob['snap']))
        except (BrokenPipeError, OSError): raise RuntimeError('A process died') from None
        self.seq = blob['snap']['b']['seq']; self.actions = list(blob['actions']); return self._wait(self.seq)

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
        if dict(blob['cfg'], birth=blob['cfg'].get('birth', 0), predators=blob['cfg'].get('predators', 0), scene=blob['cfg'].get('scene', []), body=blob['cfg'].get('body')) != self.cfg: raise ValueError('restore: different config')   # birth 없는 옛 blob은 끔
        if blob.get('snap') is None:
            obs = self.reset()
            for a in blob['actions']: obs = self.step(a)
            return obs
        if self.proc is not None and self.proc.is_alive(): return self._load(blob)
        if self.proc is not None: self.close()
        self._start(blob['snap']); self.actions = list(blob['actions']); return self._wait(self.seq)

    def show(self, d, k=None):
        """화면 'C' 패널에 보일 값(dict). k(개체 번호)를 주면 그 개체 카드에 보인다(그 개체의 앞 값을 바꾼다). 수는 소수 넷째 자리, 글은 40자까지.
        화면이 없으면 아무것도 하지 않는다."""
        if self.view is None or self.proc is None: return
        def f(v):
            if isinstance(v, (bool, np.bool_)): return bool(v)
            if isinstance(v, (int, np.integer)): return int(v)
            if isinstance(v, (float, np.floating)): return round(float(v), 4)
            return str(v)[:40]
        self.conn.send(('show', {str(a): f(v) for a, v in d.items()}, None if k is None else int(k)))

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
        self.ring.close(); self.proc = None; self._blob0 = None
