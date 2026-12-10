"""공기 격자(F04 단순화, ARCHITECTURE 2절·A17): 2 m 칸, 500 ms마다. 칸마다 산소·연기·생성 기체·수증기·냄새 넷(A117) 질량(kg)과 온도.
처방 바람(이류, 풍상 차분) + 더운 칸의 부력 상승 + 확산(K). 경계는 열려 있다: 나가는 질량은 바깥 계정으로, 들어오는 공기는 바깥의
보통 공기다(장부 이체). 칸 배열 전체가 장부의 ('air', 종) 계정 하나씩과 같다(배열 모듈 보고, 6.1절).
shortcut: 압력·운동량을 풀지 않는다(바람은 처방, 부력은 온도 차의 함수). 2 m보다 작은 닫힌 공간은 c_chem의 닫힌 부피 노드가 맡는다."""
import numpy as np

AMBIENT = 293.15
RHO, CP = 1.2, 1005.0
O2_FRAC_MASS = 0.233
SPECIES = ('O2', 'smoke', 'products', 'vapor', 'decay', 'cooked', 'body', 'green')   # 뒤 넷: 냄새(c_chem/odor, A117)
TAU = 900.0           # 바탕 공기가 날씨 기온을 따르는 시간 상수(s): 한 시간 값 사이를 이어 준다(어림)
K_DIFF = 1.0          # 난류 확산 m²/s(어림, 미검증)


class Air:
    O2_REF = O2_FRAC_MASS * RHO     # 보통 공기의 산소 밀도 kg/m³

    def __init__(self, world, center=(0.0, 0.0), half=64.0, height=16.0, cell=2.0, wind=(0.0, 0.0, 0.0), z0=-2.0):
        self.w = world; self.cell = cell; self.wind = np.asarray(wind, float)
        self.o = np.array([center[0] - half, center[1] - half, z0]); n = int(round(2 * half / cell)); nz = int(round(height / cell))
        self.shape = (n, n, nz); self.V = cell ** 3
        self.f = {s: np.zeros(self.shape) for s in SPECIES}; self.f['O2'][:] = self.O2_REF * self.V
        self.T = np.full(self.shape, AMBIENT); self.T_bg = self.T_out = AMBIENT          # 바탕 공기 온도(경계 밖 보통 공기)와 날씨 기온(한 시간마다, A90)
        for s in SPECIES: world.ledger.open(self.account(s), float(self.f[s].sum()))

    def account(self, s): return ('air', s)

    def idx(self, p):
        i = np.floor((np.asarray(p, float) - self.o) / self.cell).astype(int)
        return tuple(np.clip(i, 0, np.array(self.shape) - 1))

    def T_at(self, p): return float(self.T[self.idx(p)])
    def o2_density(self, p): return float(self.f['O2'][self.idx(p)] / self.V)
    def o2_frac(self, p): return 0.21 * self.o2_density(p) / self.O2_REF          # 부피 몫(보통 공기 0.21)
    def conc(self, p, s): return float(self.f[s][self.idx(p)] / self.V)          # kg/m³

    def take(self, p, s, amt):
        """칸에서 꺼낸다(장부 이체는 부른 쪽이 한다). 실제로 꺼낸 양을 돌려준다."""
        i = self.idx(p); got = float(min(max(amt, 0.0), self.f[s][i])); self.f[s][i] -= got; return got

    def add_mass(self, p, s, amt):
        self.f[s][self.idx(p)] += amt

    def add_heat(self, p, Q):
        self.T[self.idx(p)] += Q / (RHO * CP * self.V)

    def step(self, dt):
        """이류(바람 + 부력) → 확산 → 경계 교환. 칸 사이 이동은 닫혀 있고, 경계로 나간/들어온 양만 장부에 적는다.
        종 넷과 열(ρ c_p V T)을 한 배열(5, nx, ny, nz)로 묶어 한꺼번에 민다."""
        self.relax(dt); dx = self.cell
        buoy = np.clip(0.5 * np.sqrt(np.maximum(self.T - self.T_bg, 0.0) / self.T_bg * 9.81 * dx), 0, 2.0)
        vel = [np.full(self.shape, self.wind[0]), np.full(self.shape, self.wind[1]), self.wind[2] + buoy]
        SP = [s for s in SPECIES if s == 'O2' or self.f[s].any()]          # 빈 종은 건너뛴다: 바깥 공기에도 없어 밀고 퍼뜨려도 0이다(비트 그대로)
        K = len(SP)
        q = np.stack([self.f[s] for s in SP] + [self.T * RHO * CP * self.V])
        qa = np.array([self.O2_REF * self.V if s == 'O2' else 0.0 for s in SP] + [self.T_bg * RHO * CP * self.V])
        qa4 = qa[:, None, None, None]
        fluxv = np.zeros(K + 1)                           # 경계로 나간 양 − 들어온 양
        def padq(x, ax):                                  # 경계 밖은 보통 공기
            shp = list(x.shape); shp[ax + 1] += 2; y = np.empty(shp)
            idx = [slice(None)] * 4; idx[ax + 1] = slice(1, -1); y[tuple(idx)] = x
            for j in (0, -1): idx[ax + 1] = j; y[tuple(idx)] = qa[:, None, None]
            return y
        def S(ax, a, b, nd=4):
            o = [slice(None)] * nd; o[ax + nd - 3] = slice(a, None if b == 0 else b); return tuple(o)
        def F(ax, j, nd=4):
            o = [slice(None)] * nd; o[ax + nd - 3] = j; return tuple(o)
        for ax in range(3):
            c = np.clip(vel[ax] * dt / dx, -0.9, 0.9)    # 풍상 차분의 안정 한도(넘는 속도는 자른다)
            pad = [(0, 0)] * 3; pad[ax] = (1, 1); cp = np.pad(c, pad, mode='edge')   # 경계 밖 속도 = 경계 칸 속도
            qp = padq(q, ax)
            # 면 유속은 풍상 칸의 속도와 양: 칸에서 나가는 양과 이웃이 받는 양이 같다(질량 보존)
            out = np.abs(c)[None] * q
            inn = np.maximum(cp[S(ax, 0, -2, 3)], 0)[None] * qp[S(ax, 0, -2)] + np.maximum(-cp[S(ax, 2, 0, 3)], 0)[None] * qp[S(ax, 2, 0)]
            clo, chi = c[F(ax, 0, 3)], c[F(ax, -1, 3)]
            fluxv += ((out[F(ax, -1)] * (chi > 0)).sum((1, 2)) + (out[F(ax, 0)] * (clo < 0)).sum((1, 2))
                      - np.maximum(clo, 0).sum() * qa - np.maximum(-chi, 0).sum() * qa)   # 경계 밖에서 들어온 보통 공기
            q = q - out + inn
        D = K_DIFF * dt / dx ** 2; lap = -6 * q           # 확산(명시, K dt / dx² = 0.125 < 1/6): 경계는 보통 공기
        for ax in range(3):
            qp = padq(q, ax); lap += qp[S(ax, 0, -2)] + qp[S(ax, 2, 0)]
            fluxv += D * ((q[F(ax, 0)] - qa4[:, :, :, 0]).sum((1, 2)) + (q[F(ax, -1)] - qa4[:, :, :, 0]).sum((1, 2)))
        q = q + D * lap
        for i, s in enumerate(SP): self.f[s] = q[i]
        self.T = q[K] / (RHO * CP * self.V)
        flux = {s: float(fluxv[i]) for i, s in enumerate(SP)}
        led = self.w.ledger
        for s in SP:                                       # 경계 교환을 장부에: 장부 계정이 배열 합과 같게(경계 유량 flux[s]와 반올림까지 같다)
            d = led[self.account(s)] - float(self.f[s].sum())
            if abs(d - flux[s]) > 1e-9 * max(led[self.account(s)], 1e-6):   # 칸 사이 이동이 닫혀 있는지(경계 유량과 합의 변화가 같아야 한다)
                raise RuntimeError(f'air {s}: array change {d} != boundary flux {flux[s]}')
            if d > 0: led.transfer(self.account(s), ('external', 'world'), d)
            elif d < 0: led.transfer(('external', 'world'), self.account(s), -d)

    def relax(self, dt):
        """바탕 공기가 날씨 기온 T_out을 따른다(시간 상수 TAU): 창 공기 전체를 같은 만큼 옮긴다(불 기둥 같은 칸 차이는 그대로).
        shortcut: 창 공기의 높이별 기온(밤 역전층)이 없다. 밤 복사 냉각으로 땅이 공기보다 더 차가워지는 것도 없다."""
        d = (self.T_out - self.T_bg) * (1.0 - np.exp(-dt / TAU)); self.T_bg += d; self.T += d

    def flush(self):
        """창 공기를 바깥 보통 공기로 바꾼다(빨리감기 한 시간마다): 바람 1 m/s면 128 m 창을 2분에 지나므로 한 시간이면 창 공기는 바깥 공기다.
        종마다 차이를 바깥 계정과 이체하고 온도는 바탕 온도로. 이것이 없으면 빨리감기 동안 흙 증발이 땅 위 칸에 며칠치 쌓였다가 상세로 돌아올 때
        한꺼번에 응결해 잠열로 칸 온도가 수만 K가 됐다(EXP06, B 생리가 그 공기 온도를 읽어 드러났다)."""
        led = self.w.ledger
        for s in SPECIES:
            d = float(self.f[s].sum()) - (self.O2_REF * self.V * self.f[s].size if s == 'O2' else 0.0)
            self.f[s][:] = self.O2_REF * self.V if s == 'O2' else 0.0
            if d > 0: led.transfer(self.account(s), ('external', 'world'), min(d, led[self.account(s)]))
            elif d < 0: led.transfer(('external', 'world'), self.account(s), -d)
            r = led[self.account(s)] - float(self.f[s].sum())                          # 합의 반올림을 맞춘다
            if r > 0: led.transfer(self.account(s), led.ROUNDING, r)
            elif r < 0: led.absorb_rounding(self.account(s), -r)
        self.T[:] = self.T_bg

    def check(self):
        """배열 합 = 장부 계정(상대 1e-9)."""
        for s in SPECIES:
            a = float(self.f[s].sum()); b = self.w.ledger[self.account(s)]
            if abs(a - b) > 1e-9 * max(abs(b), 1e-6): raise RuntimeError(f'air {s} array {a} != ledger {b}')

    def state(self): return dict(f={s: self.f[s].copy() for s in SPECIES}, T=self.T.copy(), wind=self.wind.copy(), T_bg=self.T_bg, T_out=self.T_out)
    def load(self, st): self.f = {s: st['f'][s].copy() if s in st['f'] else np.zeros(self.shape) for s in SPECIES}; self.T = st['T'].copy(); self.wind = st['wind'].copy(); self.T_bg = st.get('T_bg', AMBIENT); self.T_out = st.get('T_out', AMBIENT)
