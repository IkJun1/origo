"""토양 수분 버킷(F03 단순화): 지표수 칸(1 m)마다 뿌리층 하나. 1초마다.
- 비: 침투 능력(포화 투수 Ks, 남은 공극)까지 흙으로, 넘치면 지표수로(유출은 지표수 모형이 흘린다).
- 지표수 침투: 고인 물이 같은 능력으로 흙에 스민다.
- 증발: 잠재 증발량 PET × 흙 수분 비율(β = (θ − 위조점)/(포장 용수량 − 위조점), 0~1). 고인 물은 PET 그대로. 수증기는 공기 격자 바닥 칸으로.
- 배수: 포장 용수량을 넘는 물은 하루 시간 상수로 지하수 계정으로 빠진다(shortcut: 지하수는 돌아오지 않는다. 샘·하천 기저 유출은 6단계).
- 식물 흡수: `take`(물), `take_N`(질소, 칸마다 재고. 되돌림은 없다: shortcut, 죽은 식물 분해가 생기면 돌려준다).
- 눈(A92): 그 시간 날씨가 눈(비 오는 시간 & 기온 < 0 °C)이면 내린 물은 마른 칸에 눈(지표수 계정 안의 칸별 눈 kg)으로 쌓이고, 젖은 칸에는 물로 든다.
  기온이 0 °C 위면 도일 법(DDF · (T − 0 °C), DDF 3 mm/(K·일), 탁 트인 땅의 눈 2.5~6 mm/(K·일), Hock 2003)으로 녹아 비처럼 흙이 먼저 받는다.
  shortcut: 눈에 온도·밀도 변화가 없고 해·비가 더 녹이지 않는다. 승화·바람 날림이 없다. 눈이 걷기를 늦추거나 발자국을 남기지 않는다(충돌 없음).
배열 합 = 장부 ('water', 'soil'). 모든 이동은 장부 이체다(물 수지 A).
shortcut: 증발 잠열이 땅·공기를 식히지 않는다. 젖은 흙 색이 바뀌지 않는다."""
import numpy as np
from ..m_matter import materials

RHO = 1000.0
PET = 3.0e-3 / 86400.0        # 잠재 증발량 3 mm/일(온대 봄·가을 어림). 날씨(G01)가 생기면 그것이 정한다
DRAIN_TAU = 86400.0
DDF = 3e-3 / 86400.0          # 눈 녹는 빠르기 m/(K·s)(물 환산)
T_F = 273.15


class Soil:
    ACCOUNT = ('water', 'soil'); GROUND = ('water', 'ground'); N_ACCOUNT = ('nutrient', 'soil')

    def __init__(self, world, surf, theta0=0.2):
        m = materials.get('soil'); self.w = world; self.surf = surf
        self.depth, self.por, self.fc, self.wp, self.Ks = m['bucket_depth'], m['porosity'], m['field_capacity'], m['wilting'], m['Ks']
        self.A = surf.cell ** 2
        self.S = np.full(surf.h.shape, theta0 * self.depth)          # 칸마다 흙 물 깊이(m)
        self.N = np.full(surf.h.shape, m['nitrogen'] * self.A)        # 칸마다 식물이 쓸 수 있는 질소(kg). 장부 ('nutrient', 'soil')
        led = world.ledger
        if self.N_ACCOUNT not in led.index: led.open(self.N_ACCOUNT, float(self.N.sum()))
        if self.ACCOUNT not in led.index: led.open(self.ACCOUNT, self.mass())
        if self.GROUND not in led.index: led.open(self.GROUND, 0.0)
        self.rain = 0.0; self.pet = PET; self.vapor_out = 0.0; self.dormant = False; self.T = 293.15; self.snowing = False   # 그 시간 기온과 눈(날씨)   # dormant: 상세 창 밖에 보관한 청크(A83) — 증기는 바깥 대기로

    def mass(self): return float(self.S.sum()) * self.A * RHO

    def kg(self, depth): return float(np.sum(depth)) * self.A * RHO

    def step(self, dt):
        """dt: 물리 초. 흙·눈·비·증발은 생활 시계를 따라 dt × 배율(A140)만큼 간다. 순서: 비 → 지표수 침투 → 배수 → 증발. 이체는 칸 합으로 한 번씩(배열 모듈 보고)."""
        dt = dt * getattr(self.w, 'rate', 1.0); led = self.w.ledger; s = self.surf; S = self.S; s.reconcile()
        room = np.maximum(self.por * self.depth - S, 0.0); cap = np.minimum(self.Ks * dt, room)
        if s.snow_kg > 0 and self.T > T_F:                           # 눈 녹음: 녹은 물은 흙이 먼저, 넘친 것은 그 칸 지표수(같은 계정)
            m = np.minimum(s.snow, DDF * (self.T - T_F) * dt * RHO * self.A); into = np.minimum(m / (RHO * self.A), cap)
            s.snow -= m; s.snow_kg = float(s.snow.sum()); led.transfer(s.ACCOUNT, self.ACCOUNT, self.kg(into)); S += into; cap -= into
            s.h += m / (RHO * self.A) - into; s.reset_box()
        if self.rain > 0 and self.snowing:                           # 눈: 마른 칸에 쌓이고 젖은 칸에는 물로
            r = self.rain * dt * RHO * self.A; wet = s.h > 1e-4
            led.transfer(('external', 'world'), s.ACCOUNT, r * s.h.size)
            s.h[wet] += r / (RHO * self.A); s.snow[~wet] += r; s.snow_kg = float(s.snow.sum()); s.reset_box()
        elif self.rain > 0:                                          # 비: 흙이 먼저 받고 넘친 것은 지표수로
            r = self.rain * dt; into = np.minimum(r, cap); over = r - into
            led.transfer(('external', 'world'), self.ACCOUNT, self.kg(into)); S += into; cap -= into
            if (over > 0).any(): led.transfer(('external', 'world'), s.ACCOUNT, self.kg(over)); s.h += over; s.reset_box()
        if s.box is not None:                                        # 고인 물이 스민다
            j0, j1, i0, i1 = s.box; sl = (slice(j0, j1), slice(i0, i1))
            inf = np.minimum(s.h[sl], cap[sl])
            if inf.any():
                led.transfer(s.ACCOUNT, self.ACCOUNT, self.kg(inf)); s.h[sl] -= inf; S[sl] += inf
                s.reset_box()
        dr = np.maximum(S - self.fc * self.depth, 0.0) * (1 - np.exp(-dt / DRAIN_TAU))   # 포장 용수량 위 배수
        if dr.any(): led.transfer(self.ACCOUNT, self.GROUND, self.kg(dr)); S -= dr
        beta = np.clip((S / self.depth - self.wp) / (self.fc - self.wp), 0.0, 1.0)
        ev = np.minimum(self.pet * dt * beta, S)                     # 흙 증발
        ew = np.zeros_like(S)
        if s.box is not None:                                        # 고인 물 증발
            j0, j1, i0, i1 = s.box; sl = (slice(j0, j1), slice(i0, i1)); ew[sl] = np.minimum(self.pet * dt, s.h[sl])
        self.vapor_out = 0.0
        if ev.any() or ew.any():
            S -= ev; led.transfer(self.ACCOUNT, self._vapor(), self.kg(ev))
            if ew.any(): s.h -= ew; led.transfer(s.ACCOUNT, self._vapor(), self.kg(ew)); s.reset_box()
            self._to_air(ev + ew); self.vapor_out = self.kg(ev + ew)
        s.reconcile()

    def _vapor(self):
        if self.dormant: return ('external', 'atmosphere')
        air = self.w.air; return air.account('vapor')

    def _to_air(self, depth):
        """칸별 증발량을 그 칸 바닥 위 공기 칸에 더한다(장부 이체는 부른 쪽)."""
        if self.dormant: return
        air = self.w.air; s = self.surf; ny, nx = depth.shape
        J, I = np.nonzero(depth > 0)
        if len(J) == 0: return
        x = s.o[0] + (I + 0.5) * s.cell; y = s.o[1] + (J + 0.5) * s.cell; z = s.z[J, I] + 0.1
        ix = np.floor((np.stack([x, y, z], 1) - air.o) / air.cell).astype(int); ix = np.clip(ix, 0, np.array(air.shape) - 1)
        np.add.at(air.f['vapor'], (ix[:, 0], ix[:, 1], ix[:, 2]), depth[J, I] * self.A * RHO)

    def take(self, x, y, kg, dst):
        """식물 흡수(G02): 칸의 위조점 위 물에서 kg까지 꺼내 dst로. 실제 꺼낸 양."""
        j, i = self.surf.ij(x, y); avail = max(self.S[j, i] - self.wp * self.depth, 0.0) * self.A * RHO
        got = float(min(max(kg, 0.0), avail))
        if got > 0: self.S[j, i] -= got / (self.A * RHO); self.w.ledger.transfer(self.ACCOUNT, dst, got)
        return got

    def take_N(self, x, y, kg, dst):
        """식물 질소 흡수(G02): 칸의 질소에서 kg까지. 실제 꺼낸 양."""
        j, i = self.surf.ij(x, y); got = float(min(max(kg, 0.0), self.N[j, i]))
        if got > 0: self.N[j, i] -= got; self.w.ledger.transfer(self.N_ACCOUNT, dst, got)
        return got

    def check(self):
        a, b = self.mass(), self.w.ledger[self.ACCOUNT]
        if abs(a - b) > 1e-9 * max(abs(b), 1e-6): raise RuntimeError(f'soil water array {a} != ledger {b}')
        if self.S.min() < 0: raise RuntimeError('negative soil water')
        n = float(self.N.sum()); m = self.w.ledger[self.N_ACCOUNT]
        if abs(n - m) > 1e-9 * max(m, 1e-9) or self.N.min() < 0: raise RuntimeError(f'soil N array {n} != ledger {m}')

    def state(self): return dict(S=self.S.copy(), N=self.N.copy(), rain=self.rain, pet=self.pet, T=self.T, snowing=self.snowing)
    def load(self, st): self.S = st['S'].copy(); self.N = st['N'].copy(); self.rain = st['rain']; self.pet = st['pet']; self.T = st.get('T', 293.15); self.snowing = st.get('snowing', False)
    def weather(self, wx): self.rain = wx['rain']; self.pet = wx['pet']; self.T = float(wx['T']); self.snowing = bool(wx['snow'])
