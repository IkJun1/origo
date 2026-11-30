"""열(T01·T02·T03, ARCHITECTURE 2·3.3절). 물체마다 1D 판(반두께 L = 부피/겉넓이, 겉에서 속으로 N칸, 칸 두께 등비 2배)을
암시적으로 푼다(직접 수준). 겉 칸이 바깥 열흐름(공기 대류, 복사, 불꽃, 마찰)을 받고 가운데는 대칭이다.
- 물(T02): 칸마다 물 질량을 들고, 칸 온도가 끓는점을 넘으면 넘친 에너지가 잠열로 물을 증발시킨다(가열 곡선 평탄부). 증기는 공기 격자로.
- 마찰(T03): 코어의 쌍별 마찰 일을 두 물체에 열 effusivity √(kρc) 비로 나눈다. 일은 접촉 자리의 '국소 기둥'(같은 1D 판, 넓이 = 접촉
  넓이 × 미끄러진 길이 비)에 들어간다. 국소 기둥의 겉 온도가 발화 문턱에 닿으면 그 자리에서 불이 붙는다(c_chem).
- 상세 영역의 모든 물체를 들고 있지 않는다: 열을 받기 시작한 물체만 상태를 만든다(나머지는 주변 온도).
shortcut: 국소 기둥에는 옆으로 퍼지는 전도가 없다(작은 자리를 덥게 본다). 판은 한 방향 두께만 본다(모서리·구석이 늦게 데워진다)."""
import numpy as np
from ..m_matter import materials

N = 8                      # 판 칸 수: 반무한 해석해에 겉 온도 0.1%(6칸은 8% 낮았다, T01)
AMBIENT = 293.15
SIGMA = 5.670374e-8
H_CONV = 10.0              # 자연 대류 열전달 계수 W/m²K(사전 지식)
C_WATER, L_VAP, T_BOIL = 4186.0, 2.257e6, 373.15
SPOT_T = 1.0               # 국소 기둥은 이 시간(s) 동안 마찰이 없으면 판으로 돌아간다(온도를 판 겉에 섞는다)
NEW_BODY_W = 5.0           # 열 상태가 없는 물체는 마찰 일률이 이보다 클 때만 새로 만든다(그보다 작으면 데워짐이 1 K에 못 미친다, D2)
SUSTAIN_J, SUSTAIN_TAU = 1.0, 1.0   # 문턱 밑 마찰 일도 물체마다 쌓고(시상수 1 s로 잊는다) 1 J를 넘으면 열 상태를 만든다(A108: 꾸준한 1 W 비비기가 작은 자리를 데운다)
COOL_K = 0.5               # 모든 칸이 공기 온도와 이만큼 안이고 물이 그대로면 열 상태를 지운다(주변 온도로 돌아감)


def grid(L):
    """반두께 L의 칸 두께(겉 → 속, 등비 2)와 칸 중심 사이 거리."""
    r = 2.0 ** np.arange(N); h = L[:, None] * r[None] / r.sum()
    c = np.cumsum(h, 1) - h / 2; dist = np.diff(c, axis=1)
    return h, dist


def solve(T, h, dist, k, rc, q, dt, hs=None, Tinf=None):
    """암시적 오일러 한 걸음(넓이당). T (n, N), 칸 두께 h, 칸 중심 거리 dist (n, N−1), k, ρc (n), 겉 열흐름 q (n) W/m².
    hs, Tinf: 겉 칸의 열전달 계수(W/m²K)와 바깥 온도 — 겉 손실을 암시적으로 푼다(마찰 자리처럼 겉 열흐름이 크면 명시적 복사가 발산했다)."""
    C = rc[:, None] * h / dt; G = k[:, None] / dist
    a = np.zeros_like(T); b = C.copy(); c = np.zeros_like(T); d = C * T
    b[:, :-1] += G; b[:, 1:] += G; a[:, 1:] = -G; c[:, :-1] = -G; d[:, 0] += q
    if hs is not None: b[:, 0] += hs; d[:, 0] += hs * Tinf
    n = T.shape[1]                                            # 묶음 토마스 풀이
    cp = np.zeros_like(T); dp = np.zeros_like(T)
    cp[:, 0] = c[:, 0] / b[:, 0]; dp[:, 0] = d[:, 0] / b[:, 0]
    for i in range(1, n):
        m = b[:, i] - a[:, i] * cp[:, i - 1]; cp[:, i] = c[:, i] / m; dp[:, i] = (d[:, i] - a[:, i] * dp[:, i - 1]) / m
    x = np.zeros_like(T); x[:, -1] = dp[:, -1]
    for i in range(n - 2, -1, -1): x[:, i] = dp[:, i] - cp[:, i] * x[:, i + 1]
    return x


class Body:
    """한 물체의 열 상태(판과, 있으면 국소 기둥)."""
    __slots__ = ('obj', 'L', 'A', 'T', 'water', 'spot', 'spot_A', 'spot_T', 'spot_water', 'spot_idle', 'q_ext', 'friction', 'f_area', 'f_track')

    def __init__(self, obj, L, A, water_frac, mass):
        self.obj, self.L, self.A = obj, L, A
        self.T = np.full(N, AMBIENT); h, _ = grid(np.array([L])); self.water = water_frac * mass * h[0] / L
        self.spot = False; self.spot_A = 0.0; self.spot_T = None; self.spot_water = None; self.spot_idle = 0.0
        self.q_ext = 0.0; self.friction = 0.0; self.f_area = 0.0; self.f_track = []

    def mean_T(self):
        """판의 열량 평균 온도(칸 두께 무게: 겉 칸이 얇아 단순 평균은 겉 온도 쪽으로 치우친다)."""
        return float(grid(np.array([self.L]))[0][0] @ self.T / self.L)

    def start_spot(self):
        self.spot = True; self.spot_T = self.T.copy(); self.spot_water = self.water.copy(); self.spot_idle = 0.0
        return True


class Heat:
    def __init__(self, world):
        self.w = world; self.bodies = {}; self.log = []; self.pend = {}   # pend: 열 상태 없는 물체의 쌓인 작은 마찰 일 (J, 틱)
        self.friction_in = 0.0                                 # 받은 마찰 일 합(T03 경로 시험)
        self.untracked = 0.0                                   # 열 상태 없이 흘려보낸 작은 마찰 일(D2: 에너지는 장부가 아니다)

    # ---- 상태 ----
    def get(self, obj):
        b = self.bodies.get(obj)
        if b is None:
            w = self.w; g = w.geom.get(obj); V = g.get('V', g.get('Vh'))       # 부품 형상(그릇)은 부품을 이어 붙인 열 메시
            if V is None: return None
            import trimesh
            tm = trimesh.Trimesh(V, g.get('F', g.get('Fh')), process=False); A = float(tm.area)
            mass = w.ledger[('object', obj)]
            water = w.ledger[('water', obj)] if ('water', obj) in w.ledger.index else 0.0
            L = float(abs(tm.volume)) / A                       # 판 반두께 = 부피 / 겉넓이(판이면 반두께, 막대면 r/2): 열용량이 맞는다
            b = self.bodies[obj] = Body(obj, max(L, 2e-4), A, water / mass if mass > 0 else 0.0, mass)
            air = getattr(w, 'air', None)
            if air is not None: b.T[:] = air.T_at(w.centroids([obj])[0])     # 열 상태가 없던 물체는 둘레 공기 온도다(전에는 늘 20 °C: 데워진·날씨 공기에서 COOL_K 안으로 오래 못 들어왔다)
        return b

    def T_surface(self, obj):
        b = self.bodies.get(obj)
        if b is None: return AMBIENT
        return max(b.T[0], b.spot_T[0]) if b.spot else b.T[0]

    def state(self):
        d = {k: {s: (np.copy(getattr(b, s)) if isinstance(getattr(b, s), np.ndarray) else getattr(b, s)) for s in Body.__slots__} for k, b in self.bodies.items()}
        d['__pend__'] = dict(self.pend); return d

    def load(self, st):
        self.bodies = {}; st = dict(st or {}); self.pend = dict(st.pop('__pend__', {}))
        for k, d in st.items():
            b = Body.__new__(Body)
            for s in Body.__slots__: setattr(b, s, d[s])
            self.bodies[k] = b

    def on_split(self, parent, child):
        """조각은 부모 온도를 잇는다(M03). 물은 질량 비로 나눈다(장부 이체)."""
        p = self.bodies.get(parent)
        if p is None: return
        c = self.get(child); c.T[:] = p.T
        w = self.w
        if ('water', parent) in w.ledger.index and w.ledger[('water', parent)] > 0:
            mp, mc = w.ledger[('object', parent)], w.ledger[('object', child)]; wp = w.ledger[('water', parent)]
            amt = wp * mc / (mp + mc); w.ledger.open(('water', child)); w.ledger.transfer(('water', parent), ('water', child), amt)
            p.water *= 1 - mc / (mp + mc); c.water = p.water * mc / max(mp, 1e-12)

    # ---- 입력 ----
    def _sustained(self, oa, ob, W):
        """문턱 밑 마찰 일 W를 두 물체의 쌓인 일에 더한다(시상수 SUSTAIN_TAU로 잊는다). 어느 쪽이든 SUSTAIN_J를 넘으면 참."""
        t = self.w.clock.tick; hit = False
        if not hasattr(self, 'pend'): self.pend = {}
        for o in (oa, ob):
            if o is None: continue
            acc, t0 = self.pend.get(o, (0.0, t)); acc = acc * np.exp(-(t - t0) * 0.002 / SUSTAIN_TAU) + W
            self.pend[o] = (acc, t); hit |= acc >= SUSTAIN_J
        if len(self.pend) > 256: self.pend = {o: v for o, v in self.pend.items() if v[0] * np.exp(-(t - v[1]) * 0.002 / SUSTAIN_TAU) > 1e-3}
        return hit

    def add_friction(self, rows, dt):
        """코어 쌍 요약의 마찰 일을 두 물체에 effusivity 비로 나눈다. 일의 자리는 국소 기둥이다."""
        if not len(rows): return
        w = self.w
        hot = np.array([w.objects[o]['body'] for o in self.bodies if w.objects[o]['body'] is not None], np.float64)
        keep = (rows[:, 3] / (np.maximum(rows[:, 11], 1) * dt) >= NEW_BODY_W) | np.isin(rows[:, 0], hot) | np.isin(rows[:, 1], hot)
        for i in np.nonzero(~keep & (rows[:, 3] > 0))[0]:                  # 문턱 밑: 쌓인 일이 SUSTAIN_J를 넘으면 받는다(A108)
            keep[i] = self._sustained(w.body_obj.get(int(rows[i, 0])), w.body_obj.get(int(rows[i, 1])), float(rows[i, 3]))
        self.untracked += float(rows[~keep, 3].sum())
        sel = rows[keep & (rows[:, 3] > 0)]
        for r in sel:
            a, b = int(r[0]), int(r[1]); oa, ob = w.body_obj.get(a), w.body_obj.get(b)
            if oa not in self.bodies and ob not in self.bodies and r[3] / (r[11] * dt) < NEW_BODY_W and max(self.pend.get(oa, (0.0, 0))[0], self.pend.get(ob, (0.0, 0))[0]) < SUSTAIN_J:
                self.untracked += r[3]; continue                     # 작은 마찰열(빠른 거르기)
            mats = [w.body_material(a), w.body_material(b)]
            if mats[0] is None or mats[1] is None: continue
            e = [np.sqrt(m.get('k', 1.0) * m['density'] * m.get('c', 1000.0)) for m in mats]
            n = r[8:11] / (np.linalg.norm(r[8:11]) + 1e-300)
            for o, share, nn in ((oa, e[0] / (e[0] + e[1]), n), (ob, e[1] / (e[0] + e[1]), -n)):
                if o is None or 'k' not in materials.get(w.objects[o]['material']): continue
                if o not in self.bodies and r[3] * share / (r[11] * dt) < NEW_BODY_W and self.pend.get(o, (0.0, 0))[0] < SUSTAIN_J:
                    self.untracked += r[3] * share; continue                 # 작은 마찰열: 온도에 드러나지 않는다(받은 일은 적어 둔다)
                bd = self.get(o)
                if bd is None: continue
                W = r[3] * share; bd.friction += W; self.friction_in += W
                A = patch_area(w, o, nn, r[5:8])
                R, x = w.body_frame(o); bd.f_track.append(R.T @ (r[5:8] - x))
                bd.f_area = max(bd.f_area, A)

    # ---- 한 걸음(열·불 주기 100 ms) ----
    def step(self, dt, fluxes=None, spot_fluxes=None):
        """fluxes: 물체 -> 바깥 열흐름 W/m²(불꽃·복사, c_chem이 넣는다). spot_fluxes: 국소 기둥(타는 자리)에만 드는 열흐름."""
        w = self.w; air = getattr(w, 'air', None)
        objs = [o for o in self.bodies if w.objects[o]['body'] is not None]
        if not objs: return
        for o in [o for o in self.bodies if w.objects[o]['body'] is None]: self.bodies.pop(o)
        B = [self.bodies[o] for o in objs]
        mats = [materials.get(w.objects[o]['material']) for o in objs]
        L = np.array([b.L for b in B]); k = np.array([m['k'] for m in mats]); rc = np.array([m['density'] * m['c'] for m in mats])
        eps = np.array([m.get('emissivity', 0.9) for m in mats])
        cen = w.centroids(objs)
        T_air = np.array([air.T_at(c) for c in cen]) if air else np.full(len(objs), AMBIENT)
        h, dist = grid(L)
        # 국소 기둥: 마찰을 받은 물체
        for b in B:
            if b.friction > 0:
                if not b.spot: b.start_spot()
                track = np.array(b.f_track) if b.f_track else np.zeros((1, 3))
                span = float(np.ptp(track, 0).max()) if len(track) > 1 else 0.0
                side = np.sqrt(max(b.f_area, 1e-8))
                b.spot_A = max(b.spot_A if b.spot_idle == 0 and b.spot_A else 0.0, min(b.A / 2, max(b.f_area, 1e-8) * max(1.0, span / side)))   # 미끄러진 길이만큼 넓게(움직이는 쪽은 자리가 길다)
                b.spot_idle = 0.0
            elif b.spot:
                b.spot_idle += dt
        q_ext = np.array([(fluxes or {}).get(o, 0.0) for o in objs])
        Ts = np.array([b.T[0] for b in B])
        hs = H_CONV + eps * SIGMA * (T_air ** 2 + Ts ** 2) * (T_air + Ts)     # 대류 + 선형화한 복사(암시적)
        T = solve(np.stack([b.T for b in B]), h, dist, k, rc, q_ext, dt, hs, T_air)
        W = np.stack([b.water for b in B])
        T, W, evap = self._boil(T, W, h, rc, B)
        for i, b in enumerate(B): b.T = T[i]; b.water = W[i]
        # 국소 기둥(마찰 자리): 같은 판 모형, 넓이 spot_A로 마찰 일을 넣는다
        sp = [i for i, b in enumerate(B) if b.spot]
        if sp:
            Bs = [B[i] for i in sp]; Tsp = np.stack([b.spot_T for b in Bs])
            qf = np.array([b.friction / dt / b.spot_A + (spot_fluxes or {}).get(b.obj, 0.0) for b in Bs])
            Ts0 = Tsp[:, 0]; hs2 = H_CONV + eps[sp] * SIGMA * (T_air[sp] ** 2 + Ts0 ** 2) * (T_air[sp] + Ts0)
            Tsp = solve(Tsp, h[sp], dist[sp], k[sp], rc[sp], qf + q_ext[sp], dt, hs2, T_air[sp])
            Wsp = np.stack([b.spot_water for b in Bs])
            Tsp, Wsp, ev2 = self._boil(Tsp, Wsp, h[sp], rc[sp], Bs, area=np.array([b.spot_A for b in Bs]))
            for j, b in enumerate(Bs):
                b.spot_T = Tsp[j]; b.spot_water = Wsp[j]; evap[sp[j]] += ev2[j]
                if b.spot_idle > SPOT_T and abs(b.spot_T[0] - b.T[0]) < 5.0: b.spot = False; b.f_track = []
        for b in B: b.friction = 0.0; b.f_area = 0.0; b.f_track = b.f_track[-50:]
        for i, o in enumerate(objs):                         # 증발한 물: 물체 → 공기 증기(장부)
            if evap[i] > 0:
                amt = min(evap[i], w.ledger[('water', o)]); w.ledger.transfer(('water', o), air.account('vapor') if air else ('external', 'world'), amt)
                if air: air.add_mass(cen[i], 'vapor', amt)
        bids = np.array([w.objects[o]['body'] for o in objs], np.uint32)
        w.core.set_temps(bids, np.array([self.T_surface(o) for o in objs], np.float32))
        burning = getattr(w, 'fire', None)
        for i, (o, b) in enumerate(zip(objs, B)):                # 식은 물체는 주변 온도로(열 상태를 지운다)
            if b.spot or (burning and o in burning.burn and (burning.burn[o].flaming or burning.burn[o].glowing)): continue
            if np.abs(b.T - T_air[i]).max() < COOL_K and (q_ext[i] == 0):
                self.bodies.pop(o); w.core.set_temps(np.array([w.objects[o]['body']], np.uint32), np.array([T_air[i]], np.float32))

    def _boil(self, T, W, h, rc, B, area=None):
        """끓는점을 넘은 칸: 넘친 에너지로 물을 증발시킨다(잠열). W는 칸 물 질량(kg, 판 전체 넓이 기준)."""
        A = np.array([b.A for b in B]) if area is None else area
        Atot = np.array([b.A for b in B])
        Wa = W / Atot[:, None]                                 # 넓이당 물 kg/m²
        C = rc[:, None] * h + Wa * C_WATER
        over = (T > T_BOIL) & (Wa > 0)
        E = np.where(over, C * (T - T_BOIL), 0.0)
        dm = np.minimum(Wa, E / L_VAP)
        T = np.where(over, T_BOIL + (E - dm * L_VAP) / C, T)
        Wa = Wa - dm
        evap = (dm * A[:, None]).sum(1)                       # 실제로 증발한 물 kg(자리 넓이만큼)
        return T, Wa * Atot[:, None], evap


def patch_area(w, obj, n_into_other, p):
    """접촉 넓이 어림: 그 물체를 상대 쪽 법선으로 δ0 = 0.5 mm 들어간 단면(절단의 날 넓이와 같은 계산). 최소 1 mm²."""
    from ..s_solids.cutting import tool_contact
    Vw, E = w.mesh_world(obj)
    return max(tool_contact(Vw, E, n_into_other)[0], 1e-6)
