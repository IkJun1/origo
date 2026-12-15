"""L2 동작 형태 실행기(B_REQUIREMENTS BM2·BM4, MANIPULATION_LEVELS 2절, ARCHITECTURE 15.7절 3). B 안에서 L1 명령열로 푼다.
인자는 모두 몸통 기준 좌표다. 쥔 도구·물체의 점(tool)은 손 기준 좌표로 C가 준다(C가 눈으로 어림한 값: B는 물체 형상을 모른다).
실행 중에는 자기 몸 감각(손 위치·자세)만 쓴다. 손 자세는 시작할 때 C가 준 hand_q로 고정한다.

  1 휘두르기 swing  : args = 겨냥 점 3, 방향 3, 속도, 가속 거리 run(0이면 0.30 m), 도구 점 3      (EXP01 치기)
  2 누르며 움직이기 press: args = 시작 점 3, 움직임 벡터 3, 누르는 힘 N, 주기 s, 횟수, 도구 점 3, 누르는 방향 3(0이면 아래), 모양
                      모양 0: 시작 점 둘레 ±움직임 벡터로 사인 왕복(비비기·톱질), 주기 하나가 한 번.
                      모양 1: 시작 점 → 시작 점 + 움직임 벡터를 일정 속도로 긋고 다음 번은 되돌아온다(긋기), 한 번에 주기 s.
                      움직임 벡터가 0이면 누르기만(번마다 들었다 다시 누른다: EXP05 누르기)
  3 감기 wrap       : args = 감을 점(손 기준) 3, 감은 수, 당기는 힘 N                              (EXP11 묶기, A의 wrap 명령 하나)
  4 던지기 throw    : args = 놓는 점 3, 방향 3, 속도, 가속 거리 run(0이면 0.35 m), 물체 점 3      (EXP07 던지기)

궤적은 구간 목록(최소 저크, 멈춤, 일정 가속, 등속, 누르며 왕복)이고 시작 뒤 지난 시간의 함수다. 그래서 상태가 작다(state/load).
실행 잡음(BM4): 시작할 때 겨냥 점에 표준편차 5 mm × min(1, 거리 / 10 cm) + 이동 거리의 2%, 속도에 5%를 한 번 건다(계수기 난수: 시드, 개체, 시작 틱).
  일정 몫을 짧은 움직임에서 줄인 까닭: 톱질처럼 홈에 날을 2 cm 고쳐 댈 때마다 5 mm가 새로 걸려 자르는 높이가 흩어져 홈이 깊어지지 않았다(EXP01).
누르기는 손 높이 되먹임으로 힘을 맞춘다(step). shortcut: 누르는 방향은 몸통 −z(아래)다. 실행 중 새 L2 동작 명령은 무시한다(멈추기 l2 = 5를 보낸 뒤 다음 틱에 새 동작을 시작한다). L1 손 목표에는 잡음을 걸지 않는다(L1은 직접 조종)."""
import numpy as np

SWING, PRESS, WRAP, THROW = 1, 2, 3, 4
N_ARGS = 16
DT = 0.01
M_FF = 1.5                                # kg: 던지기 앞먹임 힘의 질량(손에 걸린 자기 팔의 유효 질량 어림). shortcut: 쥔 물체 질량은 넣지 않는다(B는 모른다), 무거운 돌이 처지면 C가 run을 늘린다
K = 3000.0                                # 손 최대 강성 N/m(7.3절): 누르는 힘 = K × 목표가 표면 아래로 들어간 깊이
RAMP = 0.5                                # s: 누르기를 천천히 시작한다(EXP03 비비기와 같다)
SEEK = 0.05                               # 누르기: 계획한 면보다 이만큼 아래까지 면을 찾아 내려간다(처음 닿기 전)
SEEK_AFTER = 0.01                         # 처음 닿은 뒤: 마지막으로 닿은 깊이보다 이만큼만 더(가장자리 밖 허공으로 따라 떨어지지 않게: EXP07 도살)
CORR_MAX = 0.02                           # 손목 휨 보정 상한 m
NOISE = dict(pos=0.005, frac=0.02, speed=0.05, full=0.10)   # 일정 몫 5 mm는 10 cm 이상 움직일 때 다 걸리고 그보다 짧으면 거리에 비례(2026-11-30 위임 결정)


def minjerk(s):
    s = min(max(s, 0.0), 1.0); return 10 * s ** 3 - 15 * s ** 4 + 6 * s ** 5, 30 * s ** 2 - 60 * s ** 3 + 30 * s ** 4


def qrot(q, v):
    w, x, y, z = q; u = np.array([x, y, z]); t = 2 * np.cross(u, v); return v + w * t + np.cross(u, t)


def turn_to(q, u, d):
    """손 자세 q를 가장 적게 돌려 손 기준 축 u가 몸통 기준 방향 d를 보게 한다."""
    c = qrot(q, u); ax = np.cross(c, d); s, co = np.linalg.norm(ax), float(c @ d)
    if s < 1e-9: ax = np.cross(c, [1.0, 0, 0]) if abs(c[0]) < 0.9 else np.cross(c, [0, 1.0, 0])
    th = np.arctan2(s, co); ax = ax / np.linalg.norm(ax); w1, x1, y1, z1 = np.cos(th / 2), *(np.sin(th / 2) * ax); w2, x2, y2, z2 = q
    return np.array([w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2, w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2, w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2, w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2])


def plan(kind, a, hand0, q, rng=None, q_now=None):
    """구간 목록과 사건(놓기·감기 틱 오프셋)을 만든다. a: 인자 16, hand0: 지금 손 위치(몸통 기준), q: 명령한 손 자세(몸통 기준),
    q_now: 지금 손 자세(고유 감각). 휘두르기·던지기의 시작 자리는 지금 손 자세로 도구 점을 놓아 잡는다(무거운 도구에 손목이 처지면
    명령 자세로 잡은 도구 점이 실제와 달라 날이 계획보다 일찍 닿았다: EXP02 쪼개기에서 6 m/s 명령이 1~5 m/s로 맞음)."""
    a = np.asarray(a, float); hand0 = np.asarray(hand0, float); segs = []; ev = []
    tool = a[9:12] if kind == PRESS else a[8:11]; qt = q if q_now is None else np.asarray(q_now, float) / max(np.linalg.norm(q_now), 1e-9)
    tip0 = hand0 + qrot(qt, tool)   # 지금 도구 점(손 기준 도구 점을 지금 손에 붙인 것)
    def noisy(p, sp):
        if rng is None: return p, sp
        dist = float(np.linalg.norm(p - tip0)); sd = NOISE['pos'] * min(1.0, dist / NOISE['full']) + NOISE['frac'] * dist   # 짧게 고쳐 대는 움직임은 잡음도 작다
        return p + sd * rng.standard_normal(3), sp * (1 + NOISE['speed'] * rng.standard_normal())
    if kind in (SWING, THROW):
        tgt, d, sp, run = a[0:3], a[3:6], float(a[6]), float(a[7]) or (0.30 if kind == SWING else 0.35)
        d = d / max(np.linalg.norm(d), 1e-9); tgt, sp = noisy(tgt, sp); sp = max(sp, 0.1)
        if kind == THROW: qt = q = turn_to(qt, np.array([0.0, 0.0, -1.0]), d)   # 밀어 던지는 자세(A166): 손바닥 끝(−z)이 던지는 방향을 본다. 손바닥 아래 매단 돌을 위로 던지면 놓은 돌이 손을 뚫고 나가며 부딪혀 꺾였다
        start = tgt - d * run - qrot(qt, a[8:11])                         # 손이 설 자리: 도구 점이 겨냥 점 앞 run에(인자 8~10 = 도구 점, 지금 손 자세로)
        segs += [('mj', 0.5 if kind == SWING else 0.6, hand0, start), ('hold', 0.6 if kind == SWING else 0.3, start)]
        acc = min(0.12, run / 2) if kind == SWING else run
        t_acc = 2 * acc / sp; segs.append(('acc', t_acc, start, d, sp))
        if kind == SWING:
            segs += [('cruise', (run - acc + 0.05) / sp, start + d * acc, d, sp), ('hold', 0.3, start + d * (run - 0.05))]
        else:
            ev.append(('release', 0.9 + t_acc + 0.07 - DT, 0.9, tgt, d, sp, q))  # 물체 점이 놓는 점을 지나기 한 틱 전에 놓는다(step, 놓기는 다음 틱에 걸린다). 늦어도 등속 끝에
            end = start + d * run
            segs += [('cruise', 0.07, end, d, sp), ('mj', 0.4, end + d * sp * 0.07, end + d * sp * 0.07 - d * 0.1)]
    elif kind == PRESS:
        p0, amp, F, T, n = a[0:3], a[3:6], float(a[6]), float(a[7]) or 0.8, max(1, int(round(a[8])))
        nd = a[12:15] if np.any(a[12:15]) else np.array([0.0, 0.0, -1.0]); nd = nd / np.linalg.norm(nd); shape = int(round(a[15]))
        p0, _ = noisy(p0, 1.0); base = p0 - qrot(qt, a[9:12]); up = base - nd * 0.03; depth = max(F, 0.0) / K   # 도구 점은 지금 손 자세로
        segs.append(('mj', 0.6, hand0, up))
        for i in range(n):
            if shape == 1: seg_base, seg_amp = (base, amp) if i % 2 == 0 else (base + amp, -amp)
            else: seg_base, seg_amp = base, amp
            segs.append(('press', T, seg_base, seg_amp, depth, i == 0 or not np.any(amp), nd, base, shape))   # 천천히 누르기 시작은 첫 번에만(이어 움직이면)
            if not np.any(amp) and i < n - 1: segs.append(('mj', 0.4, base + nd * depth, up))   # 누르기만: 들었다 다시
        # 끝에서 들지 않는다: 누른 자리에서 끝나고 그 다음은 C가 정한다(EXP12: 날을 누른 채 놓는다)
    elif kind == WRAP:
        ev.append(('wrap', 0.0)); segs.append(('hold', DT / 2, hand0))           # 감기는 A 명령 하나: 그 틱에 끝난다
    return segs, ev


def evaluate(segs, t):
    """구간 목록의 시각 t 손 목표 (위치, 속도, 누르기, 가속도). 누르기 = (지금 누르는 깊이, 계획한 면 높이) 또는 None. 가속도는 일정 가속 구간만(그 밖은 0). 끝났으면 None."""
    for s in segs:
        T = s[1]
        if t <= T:
            k = s[0]
            if k == 'mj': p, dp = minjerk(t / T); return s[2] + (s[3] - s[2]) * p, (s[3] - s[2]) * dp / T, None, np.zeros(3)
            if k == 'hold': return s[2], np.zeros(3), None, np.zeros(3)
            if k == 'acc': a = s[4] / T; return s[2] + s[3] * 0.5 * a * t * t, s[3] * a * t, None, s[3] * a
            if k == 'cruise': return s[2] + s[3] * s[4] * t, s[3] * s[4], None, np.zeros(3)
            if k == 'press':
                base, amp, depth, nd, surf, shape = s[2], s[3], s[4], s[6], s[7], s[8]; ramp = min(1.0, t / RAMP) if s[5] else 1.0
                if shape == 1: pos, vel = base + amp * (t / T), amp / T
                else: w = 2 * np.pi / T; pos, vel = base + amp * np.sin(w * t), amp * w * np.cos(w * t)
                return pos + nd * depth * ramp, vel, (depth * ramp, nd, surf), np.zeros(3)
        t -= T
    return None


class L2:
    """개체별 실행 중인 동작. run[k] = dict(kind, hand, t, segs, ev, q, args) 또는 None."""
    def __init__(self, n, seed=0, noise=True):
        self.run = [None] * n; self.seed, self.noise = int(seed), noise

    def start(self, k, kind, hand, args, hand0, q, tick, q_now=None):
        rng = np.random.Generator(np.random.Philox(key=[self.seed, 100 + k], counter=[int(tick), 0, 0, 0])) if self.noise else None   # 시작마다 4개만 뽑고 시작은 틱이 떨어져 있어 수열이 겹치지 않는다
        segs, ev = plan(kind, args, hand0, q, rng, q_now)
        q = next((e[6] for e in ev if len(e) > 6), q)                     # 던지기는 B가 잡은 자세로
        self.run[k] = dict(kind=int(kind), hand=int(hand), t=0.0, segs=segs, ev=ev, q=np.asarray(q, float), args=np.asarray(args, float),
                           tool=np.asarray(args[9:12] if kind == PRESS else args[8:11], float),
                           q0=np.asarray(q if q_now is None else np.asarray(q_now, float) / max(np.linalg.norm(q_now), 1e-9), float))   # q0: 시작 자리를 잡은 손 자세

    def step(self, k, hand_now=None, q_now=None):
        """한 제어 틱: (손, 목표 위치, 목표 속도, 손 자세, 사건 목록, 앞먹임 힘) 또는 None(끝남·없음). hand_now: 그 손의 지금 위치(몸통 기준, 고유 감각).
        누르기 구간은 힘을 자기 몸 감각으로 맞춘다: 손 목표 높이 = 지금 손 높이 − 누르는 깊이(손 구동은 강성 K의 용수철이라 힘 = K × 깊이).
        면이 계획보다 낮으면 계획 면 아래 SEEK까지 내려가 찾는다(쥔 도구 끝 어림이 틀려도 정한 힘으로 누른다).
        q_now(지금 손 자세)가 있으면 도구 끝이 왕복 경로를 따르게 손 수평 목표를 고친다: 누르는 힘에 손목이 휘면(손목 강성 60 N·m/rad)
        도구 끝이 손보다 덜 움직인다."""
        r = self.run[k]
        if r is None: return None
        out = evaluate(r['segs'], r['t'])
        fired = [e[0] for e in r['ev'] if r['t'] - 1e-9 <= e[1] < r['t'] + DT - 1e-9]
        rel = [e for e in r['ev'] if len(e) > 2]                              # 던지기 놓기: 물체 점(지금 손·자세)이 놓는 점을 다음 틱 안에 지나면 지금 놓는다
        if rel and hand_now is not None and q_now is not None and r['t'] >= rel[0][2] - 1e-9:
            q1 = np.asarray(q_now, float) / max(np.linalg.norm(q_now), 1e-9)
            s = float((np.asarray(hand_now, float) + qrot(q1, r['tool']) - rel[0][3]) @ rel[0][4])
            if s + max(s - r.get('s_rel', s), 0.0) >= 0 and 'release' not in fired: fired.append('release')
            r['s_rel'] = s
        if 'release' in fired:
            r['ev'] = [e for e in r['ev'] if e[0] != 'release']               # 한 번만 놓는다
            if rel: r['v_rel'] = rel[0][4] * rel[0][5]                        # 던지기: A가 놓으며 줄 속도(계획 방향 × 잡음 걸린 속도, A166)
        r['t'] += DT
        if out is None: self.run[k] = None; return None
        x, v, press, acc = out
        if press is not None and hand_now is not None:                       # 누르는 방향 nd의 좌표 s = x·nd 로 힘을 맞춘다
            d, nd, surf = press; x = x.copy(); v = v - (v @ nd) * nd
            s_now, s_surf, s_x = float(np.asarray(hand_now) @ nd), float(surf @ nd), float(x @ nd)
            prev = r.get('s_t')
            if prev is not None and prev - s_now > 0.5 * d and d > 0: r['s_c'] = max(r.get('s_c', -np.inf), s_now)   # 닿아 있다(손 용수철이 눌림): 닿은 깊이
            lim = s_surf + d + SEEK if 's_c' not in r else r['s_c'] + d + SEEK_AFTER   # 처음 닿기 전에는 계획 면 아래 SEEK까지, 그 뒤로는 마지막 닿은 깊이 + 1 cm까지
            s_t = max(s_surf - 0.03, min(lim, s_now + d)); r['s_t'] = s_t; x += (s_t - s_x) * nd
            if q_now is not None:                                             # 끝 경로(계획 자세로 잡은 손 경로 + 도구) − 지금 자세의 도구(누르는 방향에 수직 몫)
                q1 = np.asarray(q_now, float) / max(np.linalg.norm(q_now), 1e-9); c = qrot(r['q0'], r['tool']) - qrot(q1, r['tool']); c -= (c @ nd) * nd
                x += c * min(1.0, CORR_MAX / max(float(np.linalg.norm(c)), 1e-12))   # 손목 보정은 2 cm까지(지나치면 도구를 길 밖으로 민다)
        if r['kind'] == THROW: x = np.clip(x, -1.45, 1.45)                    # 빠른 던지기의 등속 목표가 손 명령 범위(±1.5 m) 밖으로 나가 명령 전체가 거부됐다. 팔은 어차피 못 미친다
        return r['hand'], x, v, r['q'], fired, (M_FF * acc if r['kind'] == THROW else np.zeros(3))   # shortcut: 앞먹임은 던지기만(휘두르기 속도는 EXP01·02에 맞춰 둔 그대로), 휘두르기가 모자라면 넓힌다

    def active(self): return np.array([r is not None for r in self.run], bool)
    def remove(self, k): self.run.pop(k)
    def state(self): return [None if r is None else dict(r) for r in self.run]
    def load(self, st): self.run = [None if r is None else dict(r) for r in st]
