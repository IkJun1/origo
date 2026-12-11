"""용기 속 물(F01 부피 모델, F02 수위): 그릇·토기 같은 물체마다 물 부피 하나와 평평한 수면. 40 ms마다(물 모듈이 부른다).
- 속: 몸체 좌표의 볼록 껍질(안쪽 빈 곳). 입구 = 속 껍질의 가장 높은 면(몸체 좌표 z 최대인 꼭짓점들).
- 수위 L: (속 ∩ z ≤ L)의 부피 − 그 아래 잠긴 다른 몸체 부피(Jolt가 형상으로) = 물 부피. 이분법.
- 넘침: 수위가 입구의 가장 낮은 점(기울이면 내려간다)을 넘는 물은 그 점에서 떨어진다. 떨어지는 곳 아래에 다른 용기 입구가 있으면 그 용기로,
  없으면 그 자리 지표수 칸으로(붓기).
- 구멍: 구멍 수심 d에서 Q = C_d A √(2 g d)(Torricelli, C_d = 0.61). 나간 물은 넘침과 같이 떨어진다.
- 잠기면 채워진다: 입구가 지표수 수면 아래이면 그 칸 물로 입구 높이(또는 수면)까지 찬다.
- 물 질량은 용기 몸체 질량에 더한다(관성은 같은 비율로 늘린다). 속에 잠긴 몸체에는 수위 평면을 준다(부력·항력, A54).
- 얼음(A91): 물이 같은 계정 안에서 얼음 kg(ice)과 물로 나뉜다. 얼음은 수면 위에 얹힌 판(밀도 917)이라 넘침·구멍·잠긴 입구로 나가지 않는다.
  얼기·녹기는 phase.freeze가 지표수와 같은 식(수면 넓이, 얼음 층 전도)으로 계산한다.
shortcut: 그릇 벽으로 나가는 열이 없다(수면만 언다). 언 그릇을 뒤집어도 얼음은 속에 남는다. 용기 속 물은 출렁이지 않고 질량 중심을 옮기지 않는다. 비가 용기에 들어가지 않고 용기 속 물은 증발하지 않는다.
수면은 물 갱신마다 세계 좌표 다각형으로 그린다(들고 다니면 최대 40 ms 늦게 따라온다)."""
import numpy as np
from scipy.optimize import brentq
from scipy.spatial import ConvexHull

RHO = 1000.0
RHO_ICE = 917.0
G = 9.81
CD = 0.61
FILL_RATE = 0.5          # 잠긴 입구로 들어오는 물: 한 갱신에 모자란 부피의 이 몫(넘치는 입구 흐름을 늦추는 어림)


def vol_below(V, E, L):
    """볼록 꼭짓점 V(세계), 모서리 E에서 z ≤ L 부분의 부피와 그 단면 다각형(z = L)."""
    z = V[:, 2]; below = V[z <= L]
    a, b = V[E[:, 0]], V[E[:, 1]]; za, zb = a[:, 2], b[:, 2]; cross = (za - L) * (zb - L) < 0
    t = (L - za[cross]) / (zb[cross] - za[cross]); P = a[cross] + t[:, None] * (b[cross] - a[cross])
    pts = np.concatenate([below, P]) if len(P) else below
    if len(pts) < 4: return 0.0, P
    try: return float(ConvexHull(pts).volume), P
    except Exception: return 0.0, P             # 납작함(부피 0)


class Containers:
    def __init__(self, world, water):
        self.w = world; self.water = water; self.c = {}      # 물체 -> dict(cav, E, top, holes, V, L)
        self._memo = {}                                       # 수위·vol_below 캐시(A149), 스냅숏 밖: 입력이 같으면 답이 같다

    def account(self, obj): return ('water', 'in', obj)

    def add(self, obj, cavity, holes=()):
        """cavity: 몸체 좌표의 속 점 구름(볼록). holes: [(몸체 좌표 점, 넓이 m²)]."""
        h = ConvexHull(np.asarray(cavity, float)); Vc = h.points[h.vertices]
        idx = {v: i for i, v in enumerate(h.vertices)}; E = set()
        for s in h.simplices:
            for i in range(3):
                a, b = idx[s[i]], idx[s[(i + 1) % 3]]; E.add((min(a, b), max(a, b)))
        top = np.nonzero(Vc[:, 2] >= Vc[:, 2].max() - 1e-6)[0]
        self.c[obj] = dict(cav=Vc, E=np.array(sorted(E)), top=top, holes=[(np.asarray(p, float), float(A)) for p, A in holes], L=None, P=np.zeros((0, 3)))
        led = self.w.ledger
        if self.account(obj) not in led.index: led.open(self.account(obj), 0.0)
        o = self.w.core.spec(self.w.objects[obj]['body']); self.c[obj]['m0'] = o['mass']; self.c[obj]['I0'] = np.array(o['inertia'], np.float32)
        self.c[obj]['def'] = (np.asarray(cavity, float).copy(), list(holes))

    def volume(self, obj):
        """속을 차지하는 부피: 물 + 얼음(밀도 917)."""
        ice = self.c[obj].get('ice', 0.0); return (self.w.ledger[self.account(obj)] - ice) / RHO + ice / RHO_ICE

    def liquid(self, obj): return (self.w.ledger[self.account(obj)] - self.c[obj].get('ice', 0.0)) / RHO

    def pour_in(self, obj, kg, src):
        self.w.ledger.transfer(src, self.account(obj), float(kg))

    # ---- 갱신 ----
    def step(self, dt):
        """모든 용기: 수위 → 넘침·구멍(떨어진 물은 아래 용기 또는 지표수로) → 잠기면 채움 → 질량. 부력 평면 행을 돌려준다."""
        rows = []; w = self.w
        for obj in sorted(self.c):
            c = self.c[obj]
            if w.objects[obj]['body'] is None: continue
            R, x = w.body_frame(obj); V = c['cav'] @ R.T + x; c['world'] = (V, x, R)
            others = self._inside(obj, V)
            vol = self.volume(obj); L = self._level(V, c['E'], vol, others)
            spill_z, spill_p = self._spill(V[c['top']])
            cap = self._held(V, c['E'], spill_z, others)
            if vol > cap + 1e-12:                                   # 넘침(기울임·잠긴 물체·부어 넣음)
                self._drop(obj, min(vol - cap, self.liquid(obj)) * RHO, spill_p); vol = self.volume(obj); L = self._level(V, c['E'], vol, others)
            for p, A in c['holes']:                                 # 구멍
                hp = R @ p + x
                if self.liquid(obj) > 0 and L > hp[2]:
                    q = min(CD * A * np.sqrt(2 * G * (L - hp[2])) * dt, self.liquid(obj)); self._drop(obj, q * RHO, hp); vol -= q
            vol = self._fill_from_pond(obj, c, V, spill_z, spill_p, vol, others, dt)
            L = self._level(V, c['E'], vol, others) if vol > 0 else None
            c['L'] = L; c['P'] = self._vb(V, c['E'], L)[1] if L is not None else np.zeros((0, 3))
            self._mass(obj, c)
            if L is not None and len(others):
                v = w.core.poses64(np.array([w.objects[obj]['body']], np.uint32))[0, 7:10]
                for b in others: rows.append((b, [x[0], x[1], L, 0, 0, 1, *v]))
        return rows

    HEAD = 0.01          # 넘치는 물이 입구 가장자리를 덮는 높이(어림): 가장 낮은 점에서 이만큼 안의 가장자리에서 쏟아진다

    @staticmethod
    def _spill(T):
        """입구 꼭짓점(세계) T → (가장 낮은 높이, 쏟아지는 점). 입구 둘레를 따라 표본을 잡아 가장 낮은 점에서 HEAD 안의 둘레 가운데."""
        c = T.mean(0); ang = np.arctan2(T[:, 1] - c[1], T[:, 0] - c[0]); T = T[np.argsort(ang)] if np.ptp(T[:, :2], 0).min() > 1e-9 else T
        s = np.linspace(0, 1, 16, endpoint=False)[:, None, None]
        P = (T[None] * (1 - s) + np.roll(T, -1, 0)[None] * s).reshape(-1, 3)
        z = P[:, 2].min(); return z, P[P[:, 2] <= z + Containers.HEAD].mean(0)

    def _inside(self, obj, V):
        """속 경계 상자 안에 원점이 있는 다른 물체 몸체(깨어 있든 잠들었든)."""
        w = self.w; lo, hi = V.min(0) - 0.02, V.max(0) + 0.02
        ids = np.array([o['body'] for k, o in w.objects.items() if k != obj and o['body'] is not None and not o.get('static')], np.uint32)
        if len(ids) == 0: return ids
        X = w.core.poses64(ids)[:, :3]; m = ((X > lo) & (X < hi)).all(1)
        return ids[m]

    def _displaced(self, others, L):
        if len(others) == 0: return 0.0
        return float(self.w.core.submerged(others, np.array([0.0, 0.0, L]), np.array([0.0, 0.0, 1.0]))[:, 1].sum())

    def _held(self, V, E, L, others):
        return self._vb(V, E, L)[0] - self._displaced(others, L)

    def _vb(self, V, E, L):
        """vol_below 캐시(A149): 답은 (V, E, L)만의 함수라 가만있는 그릇의 넘침 한도·수면 다각형을 다시 세지 않는다."""
        key = (V.tobytes(), E.tobytes(), float(L)); memo = self._memo
        if key not in memo:
            if len(memo) > 1024: memo.clear()
            memo[key] = vol_below(V, E, L)
        return memo[key]

    def _level(self, V, E, vol, others):
        """속에서 물 부피 vol의 수위(Brent, xtol 1e-13 m, 껍질 약 10개. 이분법 40번과 8e-14 m 안에서 같다, A149). 입구 위로는 속 껍질이 없어 입구 높이에서 멈춘다."""
        lo, hi = V[:, 2].min(), V[:, 2].max()
        if vol <= 0: return lo
        # 속에 다른 몸체가 없으면 수위는 (V, E, vol)만의 함수: 가만있는 그릇은 풀이를 건너뛴다(A149)
        key = ('L', V.tobytes(), E.tobytes(), float(vol)) if len(others) == 0 else None
        if key in self._memo: return self._memo[key]
        f = lambda L: vol_below(V, E, L)[0] - self._displaced(others, L) - vol     # f(lo) < 0
        L = hi if f(hi) < 0 else brentq(f, lo, hi, xtol=1e-13)                       # 넘치게 찼으면 입구 높이
        if key is not None: self._memo[key] = L
        return L

    def _drop(self, obj, kg, p):
        """용기에서 나간 물 kg이 점 p에서 아래로 떨어진다: 그 아래 입구가 있는 다른 용기(가장 높은 것)로, 없으면 지표수 칸으로."""
        if kg <= 0: return
        src = self.account(obj); best = None
        for k, c in self.c.items():
            if k == obj or 'world' not in c: continue
            V = c['world'][0]; T = V[c['top']]
            if T[:, 2].max() < p[2] and self._in_poly(p[:2], T[:, :2]) and (best is None or T[:, 2].max() > best[1]): best = (k, T[:, 2].max())
        if best is not None: self.w.ledger.transfer(src, self.account(best[0]), float(kg))
        else: self.water.surf.add(p[0], p[1], float(kg), src)

    @staticmethod
    def _in_poly(q, P):
        if len(P) < 3: return False
        try: h = ConvexHull(P)
        except Exception: return False
        return bool((h.equations[:, :2] @ q + h.equations[:, 2] <= 1e-9).all())

    def _fill_from_pond(self, obj, c, V, spill_z, spill_p, vol, others, dt):
        """입구가 지표수 수면 아래이면 그 칸 물로 찬다(입구 높이까지, 한 갱신에 모자란 몫의 FILL_RATE)."""
        s = self.water.surf; eta, h, *_ = s.surface(np.array([spill_p[0]]), np.array([spill_p[1]]))
        if h[0] <= 1e-4 or eta[0] <= spill_z: return vol
        want = (self._held(V, c['E'], spill_z, others) - vol) * FILL_RATE
        if want <= 0: return vol
        j, i = s.ij(spill_p[0], spill_p[1])
        got = s.take(int(j), int(i), want * RHO, self.account(obj)); s.reset_box()
        return vol + got / RHO

    def _mass(self, obj, c):
        """용기 몸체 질량 = 물체 + 물(0.5% 넘게 바뀔 때만 코어에 넣는다)."""
        w = self.w; m = w.ledger[('object', obj)] + w.ledger[self.account(obj)]
        if abs(m - c.get('m_set', c['m0'])) > 0.005 * c['m0']:
            w.core.set_mass_props(w.objects[obj]['body'], float(m), (c['I0'] * (m / c['m0'])).astype(np.float32)); c['m_set'] = m

    def mesh(self, ice=False):
        """용기마다 수면 다각형(세계 좌표 삼각형 부채). ice: 얼음이 있는 용기만(그 수면은 얼음 판으로 그린다), 아니면 얼음 없는 용기만."""
        out = []
        for obj in sorted(self.c):
            if (self.c[obj].get('ice', 0.0) > 0) != ice: continue
            P = self.c[obj]['P']
            if len(P) < 3: continue
            cen = P.mean(0); ang = np.arctan2(P[:, 1] - cen[1], P[:, 0] - cen[0]); P = P[np.argsort(ang)]
            for i in range(len(P)): out.append(np.concatenate([cen, P[i], P[(i + 1) % len(P)]]))
        return np.array(out, np.float32).reshape(-1, 9)

    def state(self): return {k: dict(d=c['def'], m0=c['m0'], I0=c['I0'].copy(), L=c['L'], P=c['P'].copy(), m_set=c.get('m_set'), ice=c.get('ice', 0.0)) for k, c in self.c.items()}

    def load(self, st):
        for k, v in st.items():
            self.add(k, *v['d']); c = self.c[k]
            c['m0'] = v['m0']; c['I0'] = v['I0'].copy(); c['L'] = v['L']; c['P'] = v['P'].copy(); c['ice'] = v.get('ice', 0.0)
            if v['m_set'] is not None: c['m_set'] = v['m_set']
