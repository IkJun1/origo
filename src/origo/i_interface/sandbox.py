"""놀이터(세계 보기의 놓기·조종, A121): 관찰자 화면에서 사람·동물·돌·나무를 땅에 놓고, 개체 하나를 키보드로 조종한다.
물리 프로세스(실행기 on_command·driver)에서 돈다. 관찰자가 보낸 화면 시선이 상세 창 지형과 만나는 점에 놓는다.
조종은 B 명령 꼴(몸통 속도·회전, 손 목표, 쥐기)만 낸다: 실험 꼭두각시와 같은 길이고 몸 한계(속도 상한, 쪼그리기, 쥐기 거리)를 그대로 받는다.
놓은 물체는 세계의 바깥 계정(external)에서 들어온다(장부가 닫힌다). 놓기·조종은 기록·재생하지 않는다(사람 손이라 결정론 밖)."""
import numpy as np
from . import body_spec as bs
from .puppet import Puppet
from ..o_optics.scene import quat_mat

KINDS = {'person': '사람', 'hare': '토끼', 'deer': '사슴', 'stone': '돌', 'boulder': '바위', 'flint': '부싯돌', 'stick': '막대', 'tree': '나무', 'sapling': '어린 나무'}
REACH = 2.0          # 집기: 몸통에서 이 수평 거리 안 가장 가까운 물체(그 앞으로 걸어가 쥔다)
LIFT_MAX = 20.0      # 집을 수 있는 질량 상한(kg): 한 손 쥐기 상한(손 힘 300 N)의 절반쯤. 바위·사슴은 못 든다
STONES = dict(stone=('granite', 0.05), boulder=('granite', 0.35), flint=('flint', 0.03))   # 종류 → (재료, 점 흩어짐 m): 자연 채우기의 돌 꼴
CARRY = (0.35, -0.2, 0.05)   # 든 손 자리(몸통 기준 앞·오른쪽·위, m)


def obj(word):
    """목적격 조사: 받침이 있으면 '을', 없으면 '를'."""
    return word + ('을' if (ord(word[-1]) - 0xAC00) % 28 else '를')


def ground_hit(w, o, d, max_d=300.0, step=0.25):
    """시선(o에서 단위 방향 d)이 상세 창 지형과 처음 만나는 점 [x, y, 땅 높이]. 창 안에서 못 만나면 None."""
    o = np.asarray(o, float); d = np.asarray(d, float) / np.linalg.norm(d); a = 0.0
    below = lambda t: (o[2] + t * d[2]) <= w.ground(o[0] + t * d[0], o[1] + t * d[1])
    for t in np.arange(step, max_d, step):
        p = o + t * d
        if w.in_window(p[:2]) and below(t):
            b = t
            for _ in range(24):                                   # 앞 표본(땅 위)과 이 표본(땅 밑) 사이를 반씩
                m = 0.5 * (a + b); a, b = (a, m) if below(m) else (m, b)
            p = o + b * d; return np.array([p[0], p[1], w.ground(p[0], p[1])])
        a = t
    return None


def put(w, kind, x, y, yaw=0.0):
    """사람이 아닌 kind(KINDS)를 (x, y) 땅 위에 놓는다(놀이터와 Env 장면, A146). 만든 물체(동물·나무는 그 번호)."""
    g = w.ground(x, y); rng = np.random.default_rng([w.seed, 121, w.clock.tick, len(w.objects)])
    q = [np.cos(yaw / 2), 0, 0, np.sin(yaw / 2)]
    if kind in ('hare', 'deer'): return w.animals.add('hare_wild' if kind == 'hare' else 'deer', [x, y, g], yaw)
    if kind in STONES:                                         # 자연 채우기(nature.populate)와 같은 꼴의 돌
        mat, s = STONES[kind]; pts = rng.normal(0, s, (16, 3)) * [1, rng.uniform(0.6, 1), rng.uniform(0.4, 0.8)]
        return w.add_object(mat, 'hull', pts, [x, y, g - pts[:, 2].min() + 0.01], q=q)
    if kind == 'stick': return w.add_object('wood', 'box', [0.3, 0.02, 0.02], [x, y, g + 0.03], q=q, grain=[1, 0, 0])
    # shortcut: 놓은 나무는 이웃 수관을 피하지 않는다(trunks=[]), 겹치게 놓으면 수관이 서로 박힌다. 겹침이 문제 되면 nature의 줄기 목록을 넘긴다
    t = w.nature.tree(x, y, rng, kind == 'sapling', [])
    if kind == 'tree': w.nature.branches([t], rng)
    return t['tr']


class Sandbox:
    def __init__(self, w, max_agents, notes):
        """max_agents: 실행기 버스의 개체 칸 수. notes: 관찰자 알림으로 보낼 글 목록(실행기가 비운다)."""
        self.max_agents, self.notes = max_agents, notes
        self.set_world(w); self.player = None

    def set_world(self, w):
        """복원·장면 바꾸기 뒤: 새 세계의 개체마다 꼭두각시(손은 그 자리)."""
        self.w = w; self.p = [Puppet(w, k) for k in range(len(w.agents))]; self.task = None; self.drive = (0.0, 0.0, 0.0, False)
        if getattr(self, 'player', None) is not None and self.player >= len(w.agents): self.player = None

    # ---- 놓기 ----
    def place(self, kind, x, y, yaw=0.0):
        """(x, y) 땅 위에 kind를 놓는다. 만든 것(개체 번호 또는 물체 번호). 놓을 수 없으면 ValueError(이유)."""
        w = self.w
        if kind not in KINDS: raise ValueError(f'모르는 종류 {kind}')
        if not w.in_window((x, y)): raise ValueError('상세 창(128 m) 밖이라 놓을 수 없습니다')
        if kind == 'person':
            if len(w.agents) >= self.max_agents: raise ValueError(f'사람은 {self.max_agents}명까지 놓을 수 있습니다')
            k = w.add_agent(x, y, yaw); self.p.append(Puppet(w, k)); return k
        return put(w, kind, x, y, yaw)

    # ---- 조종 ----
    def command(self, m):
        """관찰자 명령. 돌려주는 글은 곧바로 알림."""
        c = m[0]
        if c == 'place':
            _, kind, o, d, cam_yaw = m; p = ground_hit(self.w, o, d)
            if p is None: return '그 자리에 땅이 없습니다(상세 창 안 땅을 누르세요)'
            try: self.place(kind, p[0], p[1], cam_yaw + np.pi)       # 사람·동물은 보는 쪽(카메라)을 향한다
            except ValueError as e: return str(e)
            return f'{obj(KINDS[kind])} 놓았습니다'
        if c == 'play':
            k = m[1]
            if k is None or k < 0:                                   # 개체가 없으면 화면 가운데 땅에 사람을 놓고 조종한다
                if self.w.agents: k = 0
                else:
                    p = ground_hit(self.w, m[2], m[3])
                    if p is None: return '사람을 놓을 땅이 화면 가운데에 없습니다'
                    try: k = self.place('person', p[0], p[1], m[4] + np.pi)
                    except ValueError as e: return str(e)
            if k >= len(self.w.agents): return '그 개체가 없습니다'
            self.player = k; self.task = None; self.drive = (0.0, 0.0, 0.0, False); return f'개체 {k + 1}{"을" if k + 1 in (1, 3, 6, 7, 8) else "를"} 조종합니다'
        if c == 'play_stop': self.player = None; self.task = None; return None
        if c == 'drive': self.drive = tuple(m[1:5]); return None
        if c == 'head' and self.player is not None:               # [ ]: 고개 좌우 한 칸(1.3/3 rad, A125). 몸통은 그대로, 동작 중에도 된다
            p = self.p[self.player]; p.turn_head(p.gaze_yaw + (1.3 / 3 if m[1] == 'left' else -1.3 / 3)); return None
        if c == 'act' and self.player is not None:
            if self.task is not None: return '앞 동작을 하는 중입니다'
            p = self.p[self.player]
            if m[1] == 'squat': self.task = p.squat(not p.posture)
            elif m[1] == 'grab': self.task = self._grab()
        return None

    def _grab(self):
        """오른손에 쥔 것이 있으면 놓고, 없으면 가까운 물체 앞으로 걸어가 쪼그려 쥔 뒤 들고 선다(실험 EXP01 집기와 같은 손 동작)."""
        from ..experiments.exp01 import pick
        w, p, h = self.w, self.p[self.player], 1
        if p.held(h) is not None:
            p.release(h); yield from p.wait(0.3); p.hold(h); self.notes.append('놓았습니다'); return
        c, _ = p.torso(); best = None; mine = {b for a in w.agents for b in (a['torso'], *a['upper'], *a['fore'], *a['hand'])}
        for o, ob in w.objects.items():
            b = ob['body']
            if b is None or ob.get('static') or b in mine or o in w.nature.roots or w.ledger[('object', o)] > LIFT_MAX: continue
            x = w.body_frame(o)[1]; r = float(np.hypot(*(x[:2] - c[:2])))
            if r < REACH and abs(x[2] - (c[2] - bs.TORSO['z'])) < 1.0 and (best is None or r < best[0]): best = (r, o, x)
        if best is None: self.notes.append(f'{REACH:g} m 안에 들 만한 물체가 없습니다({LIFT_MAX:g} kg 넘는 것은 못 든다)'); return
        _, o, x = best; d = x[:2] - c[:2]; yaw = float(np.arctan2(d[1], d[0])); d /= np.linalg.norm(d) + 1e-9
        l = np.array([-d[1], d[0]])                              # 물체가 몸통 앞 0.32 m, 오른쪽 0.12 m(오른 어깨 밑)에 오게 선다: 쪼그리면 어깨 0.60 m, 팔 0.57 m
        yield from p.walk_to(*(x[:2] - 0.32 * d + 0.12 * l), yaw, tol=0.03)
        low = w.mesh_world(o)[0][:, 2].max() < w.ground(*x[:2]) + 0.8
        if low: yield from p.squat(True)
        rec = {}; yield from pick(dict(world=w, puppet=p), rec, o)
        if rec.get('picked'):
            t, qt = p.torso(); yield from p.goto(h, t + quat_mat(np.asarray(qt)[None])[0] @ CARRY, T=0.6)
        if low: yield from p.squat(False)
        self.notes.append('들었습니다(오른손)' if rec.get('picked') else '쥐지 못했습니다')

    def rows(self):
        """제어 틱마다 모든 개체의 B 명령 행(조종하지 않는 개체는 손을 그 자리에 두고 선다)."""
        from . import contract
        for k, p in enumerate(self.p):
            if k != self.player: continue
            if self.task is not None:
                p.row[0:3] = 0
                try: next(self.task)
                except StopIteration: self.task = None
                continue
            fwd, side, cam_yaw, run = self.drive
            if not (fwd or side): p.row[0:3] = 0; continue
            _, qt = p.torso(); R = quat_mat(np.asarray(qt)[None])[0]; ya = float(np.arctan2(R[1, 0], R[0, 0]))
            cy, sy = np.cos(cam_yaw), np.sin(cam_yaw); d = np.array([fwd * cy - side * sy, fwd * sy + side * cy, 0.0])   # 카메라 기준 앞·왼쪽
            v = R.T @ (d / np.linalg.norm(d) * (bs.RUN if run else bs.WALK))                  # 몸 상한(지형·짐·쪼그림)은 코어가 건다
            ey = (cam_yaw - ya + np.pi) % (2 * np.pi) - np.pi                                 # 걷는 동안 몸을 카메라 쪽으로 돌린다(3인칭)
            p.row[0:3] = [v[0], v[1], float(np.clip(3.0 * ey, -2.0, 2.0))]
        return np.stack([p.apply() for p in self.p]) if self.p else np.zeros((0, len(contract.zero_row())), np.float32)
