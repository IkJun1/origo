"""L2 동작 형태 실행기(B_REQUIREMENTS BM2·BM4, MANIPULATION_LEVELS 2절, ARCHITECTURE 15.7절 3). B 안에서 L1 명령열로 푼다.
인자는 모두 몸통 기준 좌표다. 쥔 도구·물체의 점(tool)은 손 기준 좌표로 C가 준다(C가 눈으로 어림한 값: B는 물체 형상을 모른다).
실행 중에는 자기 몸 감각(손 위치·자세)만 쓴다. 손 자세는 시작할 때 C가 준 hand_q로 고정한다.

  1 휘두르기 swing  : args = 겨냥 점 3, 방향 3, 속도, 가속 거리 run(0이면 0.30 m), 도구 점 3      (EXP01 치기)
  2 누르며 움직이기 press: args = 시작 점 3, 왕복 진폭 벡터 3, 누르는 힘 N, 주기 s, 횟수, 도구 점 3   (EXP03 비비기·EXP05 누르기)
  3 감기 wrap       : args = 감을 점(손 기준) 3, 감은 수, 당기는 힘 N                              (EXP11 묶기, A의 wrap 명령 하나)
  4 던지기 throw    : args = 놓는 점 3, 방향 3, 속도, 가속 거리 run(0이면 0.35 m), 물체 점 3      (EXP07 던지기)

궤적은 구간 목록(최소 저크, 멈춤, 일정 가속, 등속, 누르며 왕복)이고 시작 뒤 지난 시간의 함수다. 그래서 상태가 작다(state/load).
실행 잡음(BM4): 시작할 때 겨냥 점에 표준편차 5 mm + 이동 거리의 2%, 속도에 5%를 한 번 건다(계수기 난수: 시드, 개체, 시작 틱).
누르기는 손 높이 되먹임으로 힘을 맞춘다(step). shortcut: 누르는 방향은 몸통 −z(아래)다. 실행 중 새 L2 명령은 무시한다(끝나야 다음을 받는다). L1 손 목표에는 잡음을 걸지 않는다(L1은 직접 조종)."""
import numpy as np

SWING, PRESS, WRAP, THROW = 1, 2, 3, 4
N_ARGS = 12
DT = 0.01
K = 3000.0                                # 손 최대 강성 N/m(7.3절): 누르는 힘 = K × 목표가 표면 아래로 들어간 깊이
RAMP = 0.5                                # s: 누르기를 천천히 시작한다(EXP03 비비기와 같다)
SEEK = 0.05                               # 누르기: 계획한 면보다 이만큼 아래까지 면을 찾아 내려간다
NOISE = dict(pos=0.005, frac=0.02, speed=0.05)


def minjerk(s):
    s = min(max(s, 0.0), 1.0); return 10 * s ** 3 - 15 * s ** 4 + 6 * s ** 5, 30 * s ** 2 - 60 * s ** 3 + 30 * s ** 4


def qrot(q, v):
    w, x, y, z = q; u = np.array([x, y, z]); t = 2 * np.cross(u, v); return v + w * t + np.cross(u, t)


def plan(kind, a, hand0, q, rng=None):
    """구간 목록과 사건(놓기·감기 틱 오프셋)을 만든다. a: 인자 12, hand0: 지금 손 위치(몸통 기준), q: 손 자세(몸통 기준)."""
    a = np.asarray(a, float); hand0 = np.asarray(hand0, float); segs = []; ev = []
    def noisy(p, sp):
        if rng is None: return p, sp
        sd = NOISE['pos'] + NOISE['frac'] * float(np.linalg.norm(p - hand0))
        return p + sd * rng.standard_normal(3), sp * (1 + NOISE['speed'] * rng.standard_normal())
    if kind in (SWING, THROW):
        tgt, d, sp, run = a[0:3], a[3:6], float(a[6]), float(a[7]) or (0.30 if kind == SWING else 0.35)
        d = d / max(np.linalg.norm(d), 1e-9); tgt, sp = noisy(tgt, sp); sp = max(sp, 0.1)
        start = tgt - d * run - qrot(q, a[8:11])                          # 손이 설 자리: 도구 점이 겨냥 점 앞 run에(인자 8~10 = 도구 점)
        segs += [('mj', 0.5 if kind == SWING else 0.6, hand0, start), ('hold', 0.6 if kind == SWING else 0.3, start)]
        acc = min(0.12, run / 2) if kind == SWING else run
        t_acc = 2 * acc / sp; segs.append(('acc', t_acc, start, d, sp))
        if kind == SWING:
            segs += [('cruise', (run - acc + 0.05) / sp, start + d * acc, d, sp), ('hold', 0.3, start + d * (run - 0.05))]
        else:
            ev.append(('release', 0.9 + t_acc - DT))                     # 지나기 한 틱 전에 놓는다(놓기는 다음 틱에 걸린다)
            end = start + d * run
            segs += [('cruise', 0.07, end, d, sp), ('mj', 0.4, end + d * sp * 0.07, end + d * sp * 0.07 - d * 0.1)]
    elif kind == PRESS:
        p0, amp, F, T, n = a[0:3], a[3:6], float(a[6]), float(a[7]) or 0.8, max(1, int(round(a[8])))
        p0, _ = noisy(p0, 1.0); base = p0 - qrot(q, a[9:12]); up = base + [0, 0, 0.03]; depth = max(F, 0.0) / K
        segs.append(('mj', 0.6, hand0, up))
        for i in range(n):
            segs.append(('press', T, base, amp, depth, i == 0 or not np.any(amp)))   # 천천히 누르기 시작(0.2 s)은 첫 주기에만(왕복은 이어진다)
            if not np.any(amp): segs.append(('mj', 0.4, base - [0, 0, depth], up))   # 누르기만: 들었다 다시
        segs.append(('mj', 0.4, base if np.any(amp) else up, up + [0, 0, 0.03]))
    elif kind == WRAP:
        ev.append(('wrap', 0.0)); segs.append(('hold', 0.3, hand0))
    return segs, ev


def evaluate(segs, t):
    """구간 목록의 시각 t 손 목표 (위치, 속도, 누르기). 누르기 = (지금 누르는 깊이, 계획한 면 높이) 또는 None. 끝났으면 None."""
    for s in segs:
        T = s[1]
        if t <= T:
            k = s[0]
            if k == 'mj': p, dp = minjerk(t / T); return s[2] + (s[3] - s[2]) * p, (s[3] - s[2]) * dp / T, None
            if k == 'hold': return s[2], np.zeros(3), None
            if k == 'acc': a = s[4] / T; return s[2] + s[3] * 0.5 * a * t * t, s[3] * a * t, None
            if k == 'cruise': return s[2] + s[3] * s[4] * t, s[3] * s[4], None
            if k == 'press':
                base, amp, depth = s[2], s[3], s[4]; w = 2 * np.pi / T; ramp = min(1.0, t / RAMP) if s[5] else 1.0
                return base + amp * np.sin(w * t) - np.array([0, 0, depth * ramp]), amp * w * np.cos(w * t), (depth * ramp, float(base[2]))
        t -= T
    return None


class L2:
    """개체별 실행 중인 동작. run[k] = dict(kind, hand, t, segs, ev, q, args) 또는 None."""
    def __init__(self, n, seed=0, noise=True):
        self.run = [None] * n; self.seed, self.noise = int(seed), noise

    def start(self, k, kind, hand, args, hand0, q, tick):
        rng = np.random.Generator(np.random.Philox(key=[self.seed, 100 + k], counter=[int(tick), 0, 0, 0])) if self.noise else None
        segs, ev = plan(kind, args, hand0, q, rng)
        self.run[k] = dict(kind=int(kind), hand=int(hand), t=0.0, segs=segs, ev=ev, q=np.asarray(q, float), args=np.asarray(args, float),
                           tool=np.asarray(args[9:12] if kind == PRESS else args[8:11], float))

    def step(self, k, hand_now=None, q_now=None):
        """한 제어 틱: (손, 목표 위치, 목표 속도, 손 자세, 사건 목록) 또는 None(끝남·없음). hand_now: 그 손의 지금 위치(몸통 기준, 고유 감각).
        누르기 구간은 힘을 자기 몸 감각으로 맞춘다: 손 목표 높이 = 지금 손 높이 − 누르는 깊이(손 구동은 강성 K의 용수철이라 힘 = K × 깊이).
        면이 계획보다 낮으면 계획 면 아래 SEEK까지 내려가 찾는다(쥔 도구 끝 어림이 틀려도 정한 힘으로 누른다).
        q_now(지금 손 자세)가 있으면 도구 끝이 왕복 경로를 따르게 손 수평 목표를 고친다: 누르는 힘에 손목이 휘면(손목 강성 60 N·m/rad)
        도구 끝이 손보다 덜 움직인다."""
        r = self.run[k]
        if r is None: return None
        out = evaluate(r['segs'], r['t'])
        fired = [e for e, at in r['ev'] if r['t'] - 1e-9 <= at < r['t'] + DT - 1e-9]
        r['t'] += DT
        if out is None: self.run[k] = None; return None
        x, v, press = out
        if press is not None and hand_now is not None:
            d, z0 = press; x = x.copy(); x[2] = min(z0 + 0.03, max(z0 - d - SEEK, float(hand_now[2]) - d)); v = v.copy(); v[2] = 0.0
            if q_now is not None:                                             # 끝 경로(계획 자세로 잡은 손 경로 + 도구) − 지금 자세의 도구
                q1 = np.asarray(q_now, float) / max(np.linalg.norm(q_now), 1e-9); x[:2] += (qrot(r['q'], r['tool']) - qrot(q1, r['tool']))[:2]
        return r['hand'], x, v, r['q'], fired

    def active(self): return np.array([r is not None for r in self.run], bool)
    def remove(self, k): self.run.pop(k)
    def state(self): return [None if r is None else dict(r) for r in self.run]
    def load(self, st): self.run = [None if r is None else dict(r) for r in st]
