"""공기 격자(F04 단순화, ARCHITECTURE 2절·A17): 2 m 칸, 500 ms마다. 칸마다 산소·연기·생성 기체·수증기 질량(kg)과 온도.
처방 바람(이류, 풍상 차분) + 더운 칸의 부력 상승 + 확산(K). 경계는 열려 있다: 나가는 질량은 바깥 계정으로, 들어오는 공기는 바깥의
보통 공기다(장부 이체). 칸 배열 전체가 장부의 ('air', 종) 계정 하나씩과 같다(배열 모듈 보고, 6.1절).
shortcut: 압력·운동량을 풀지 않는다(바람은 처방, 부력은 온도 차의 함수). 2 m보다 작은 닫힌 공간은 c_chem의 닫힌 부피 노드가 맡는다."""
import numpy as np

AMBIENT = 293.15
RHO, CP = 1.2, 1005.0
O2_FRAC_MASS = 0.233
SPECIES = ('O2', 'smoke', 'products', 'vapor')
K_DIFF = 1.0          # 난류 확산 m²/s(어림, 미검증)


class Air:
    O2_REF = O2_FRAC_MASS * RHO     # 보통 공기의 산소 밀도 kg/m³

    def __init__(self, world, center=(0.0, 0.0), half=64.0, height=24.0, cell=2.0, wind=(0.0, 0.0, 0.0), z0=-2.0):
        self.w = world; self.cell = cell; self.wind = np.asarray(wind, float)
        self.o = np.array([center[0] - half, center[1] - half, z0]); n = int(round(2 * half / cell)); nz = int(round(height / cell))
        self.shape = (n, n, nz); self.V = cell ** 3
        self.f = {s: np.zeros(self.shape) for s in SPECIES}; self.f['O2'][:] = self.O2_REF * self.V
        self.T = np.full(self.shape, AMBIENT)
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
        """이류(바람 + 부력) → 확산 → 경계 교환. 칸 사이 이동은 닫혀 있고, 경계로 나간/들어온 양만 장부에 적는다."""
        dx = self.cell
        buoy = np.clip(0.5 * np.sqrt(np.maximum(self.T - AMBIENT, 0.0) / AMBIENT * 9.81 * dx), 0, 2.0)
        vel = [np.full(self.shape, self.wind[0]), np.full(self.shape, self.wind[1]), self.wind[2] + buoy]
        amb = {s: (self.O2_REF * self.V if s == 'O2' else 0.0) for s in SPECIES}
        flux = {s: 0.0 for s in SPECIES}                  # 경계로 나간 양 − 들어온 양
        for s in (*SPECIES, 'T'):
            q = self.T * RHO * CP * self.V if s == 'T' else self.f[s]; qa = AMBIENT * RHO * CP * self.V if s == 'T' else amb[s]
            for ax in range(3):
                c = np.clip(vel[ax] * dt / dx, -0.9, 0.9)          # 풍상 차분의 안정 한도(넘는 속도는 자른다)
                pad = [(0, 0)] * 3; pad[ax] = (1, 1)
                qp = np.pad(q, pad, constant_values=qa)            # 경계 밖은 보통 공기
                cp = np.pad(c, pad, mode='edge')                   # 경계 밖 속도 = 경계 칸 속도
                sl = lambda a, b: tuple(slice(a, (None if b == 0 else b)) if k == ax else slice(None) for k in range(3))
                # 면 유속은 풍상 칸의 속도와 양: 칸에서 나가는 양과 이웃이 받는 양이 같다(질량 보존)
                out = np.abs(c) * q
                inn = np.maximum(cp[sl(0, -2)], 0) * qp[sl(0, -2)] + np.maximum(-cp[sl(2, 0)], 0) * qp[sl(2, 0)]
                if s != 'T':
                    lo = tuple(0 if k == ax else slice(None) for k in range(3)); hi = tuple(-1 if k == ax else slice(None) for k in range(3))
                    flux[s] += float((out[hi] * (c[hi] > 0)).sum() + (out[lo] * (c[lo] < 0)).sum()
                                     - (np.maximum(c[lo], 0) * qa).sum() - (np.maximum(-c[hi], 0) * qa).sum())   # 경계 밖(속도 = 경계 칸)에서 들어온 보통 공기
                q = q - out + inn
            # 확산(명시, K dt / dx² = 0.125 < 1/6): 경계는 보통 공기
            D = K_DIFF * dt / dx ** 2; lap = -6 * q
            for ax in range(3):
                pad = [(0, 0)] * 3; pad[ax] = (1, 1); qp = np.pad(q, pad, constant_values=qa)
                sl = lambda a, b: tuple(slice(a, (None if b == 0 else b)) if k == ax else slice(None) for k in range(3))
                lap = lap + qp[sl(0, -2)] + qp[sl(2, 0)]
                if s != 'T':
                    lo = tuple(0 if k == ax else slice(None) for k in range(3)); hi = tuple(-1 if k == ax else slice(None) for k in range(3))
                    flux[s] += float(D * ((q[lo] - qa).sum() + (q[hi] - qa).sum()))
            q = q + D * lap
            if s == 'T': self.T = q / (RHO * CP * self.V)
            else: self.f[s] = q
        led = self.w.ledger
        for s in SPECIES:                                  # 경계 교환을 장부에: 장부 계정이 배열 합과 같게(경계 유량 flux[s]와 반올림까지 같다)
            d = led[self.account(s)] - float(self.f[s].sum())
            if abs(d - flux[s]) > 1e-9 * max(led[self.account(s)], 1e-6):   # 칸 사이 이동이 닫혀 있는지(경계 유량과 합의 변화가 같아야 한다)
                raise RuntimeError(f'air {s}: array change {d} != boundary flux {flux[s]}')
            if d > 0: led.transfer(self.account(s), ('external', 'world'), d)
            elif d < 0: led.transfer(('external', 'world'), self.account(s), -d)

    def check(self):
        """배열 합 = 장부 계정(상대 1e-9)."""
        for s in SPECIES:
            a = float(self.f[s].sum()); b = self.w.ledger[self.account(s)]
            if abs(a - b) > 1e-9 * max(abs(b), 1e-6): raise RuntimeError(f'air {s} array {a} != ledger {b}')

    def state(self): return dict(f={s: self.f[s].copy() for s in SPECIES}, T=self.T.copy(), wind=self.wind.copy())
    def load(self, st): self.f = {s: st['f'][s].copy() for s in SPECIES}; self.T = st['T'].copy(); self.wind = st['wind'].copy()
