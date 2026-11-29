"""지표수(F01 단순화, ARCHITECTURE 2절·A17): 지형 위 2.5D 얕은 물. 1 m 칸, 40 ms마다.
얕은 물 방정식 1차 유한 체적(HLL 유속 + 정수압 재구성, Audusse 2004: 정지한 호수가 그대로, 수심이 음수가 되지 않음) + Manning 마찰(음해).
한 갱신의 칸 계산은 C++(`cpp/water.cpp`, 작은 상자에서 numpy 고정 비용이 컸다). 2차 재구성은 1 m 칸 댐 붕괴 앞머리가 나아지지 않아 쓰지 않는다(A53).
젖은 칸의 경계 상자(+2칸)만 계산한다. 바깥 경계는 열려 있다(나간 물은 바깥 계정). 칸 배열 합이 장부의 ('water', 'surface') 계정과 같다(6.1절).
shortcut: 물체가 밀어낸 부피가 수면을 올리지 않고 물체가 물을 끌지 않는다(부력·항력은 물체 쪽만, F02). 용기 속 물은 container.py."""
import numpy as np
from .. import _core

G = 9.81
RHO = 1000.0
H_DRY = 1e-4          # 이보다 얕으면 속도 0(수심은 그대로 둔다: 질량 보존)
CFL = 0.45
MANNING = 0.03        # 흙 바닥 자연 수로(s/m^(1/3), 어림)


class SurfaceWater:
    ACCOUNT = ('water', 'surface')

    def __init__(self, ledger, bed, cell=1.0, origin=(-64.0, -64.0), manning=MANNING):
        """bed: 칸 가운데 바닥 높이 (ny, nx), 행 = y. origin: 칸 (0, 0)의 모서리 좌표."""
        self.led = ledger; self.z = np.asarray(bed, float); self.cell = float(cell); self.o = np.asarray(origin, float); self.n_man = manning
        self.ice = np.zeros_like(self.z); self.ice_kg = 0.0     # 칸별 얼음 kg(같은 지표수 계정 안: 흐르지 않고 스미지 않는다, A90)
        self.snow = np.zeros_like(self.z); self.snow_kg = 0.0   # 칸별 쌓인 눈 kg(물 환산, 같은 계정: 흐르지 않고 녹아야 스민다, A92)
        self.h = np.zeros_like(self.z); self.hu = np.zeros_like(self.z); self.hv = np.zeros_like(self.z)
        if ledger is not None and self.ACCOUNT not in ledger.index: ledger.open(self.ACCOUNT, 0.0)
        self.outflow = 0.0                 # 마지막 갱신에서 경계로 나간 질량(kg)
        self.box = None                    # 물이 있는 칸(h > 0)을 담는 상자 (j0, j1, i0, i1). 밖은 모두 0이다(계산·검사를 상자 안에서만)

    # ---- 칸 찾기 ----
    def ij(self, x, y):
        i = np.floor((np.asarray(x, float) - self.o[0]) / self.cell).astype(int); j = np.floor((np.asarray(y, float) - self.o[1]) / self.cell).astype(int)
        ny, nx = self.h.shape
        return np.clip(j, 0, ny - 1), np.clip(i, 0, nx - 1)

    def mass(self):
        if self.box is None: return self.ice_kg + self.snow_kg
        j0, j1, i0, i1 = self.box; return float(self.h[j0:j1, i0:i1].sum()) * self.cell ** 2 * RHO + self.ice_kg + self.snow_kg

    def _grow(self, j, i):
        b = self.box; self.box = (j, j + 1, i, i + 1) if b is None else (min(b[0], j), max(b[1], j + 1), min(b[2], i), max(b[3], i + 1))

    def reset_box(self):
        J, I = np.nonzero(self.h > 0); self.box = None if len(J) == 0 else (int(J.min()), int(J.max()) + 1, int(I.min()), int(I.max()) + 1)

    def add(self, x, y, kg, src):
        """물 kg을 (x, y) 칸에 넣는다(src 계정에서 이체)."""
        if kg <= 0: return
        self.led.transfer(src, self.ACCOUNT, float(kg)); j, i = self.ij(x, y); self.h[j, i] += kg / (RHO * self.cell ** 2); self._grow(int(j), int(i))

    def take(self, j, i, kg, dst):
        """칸에서 꺼낸다(dst 계정으로). 실제로 꺼낸 양을 돌려준다."""
        got = float(min(max(kg, 0.0), self.h[j, i] * RHO * self.cell ** 2))
        if got > 0: self.h[j, i] -= got / (RHO * self.cell ** 2); self.led.transfer(self.ACCOUNT, dst, got)
        return got

    def reconcile(self):
        """배열 합과 계정의 반올림 차(칸마다 더하고 빼는 순서가 달라 남는 1e-10 kg 꼴)를 반올림 계정과 맞춘다(A13)."""
        L = self.led; d = L[self.ACCOUNT] - self.mass()
        if d > 0: L.transfer(self.ACCOUNT, L.ROUNDING, min(d, L[self.ACCOUNT]))
        elif d < 0: L.absorb_rounding(self.ACCOUNT, -d)

    def surface(self, x, y):
        """(수면 높이, 수심, 속도 u, v, 수면 기울기 ∂η/∂x, ∂η/∂y) — 칸 값(기울기는 이웃 칸 중앙 차분)."""
        j, i = self.ij(x, y); ny, nx = self.h.shape
        h = self.h[j, i]; wet = h > H_DRY; ec = self.z[j, i] + h
        u = np.where(wet, self.hu[j, i] / np.maximum(h, H_DRY), 0.0); v = np.where(wet, self.hv[j, i] / np.maximum(h, H_DRY), 0.0)
        def e(jj, ii): return np.where(self.h[jj, ii] > H_DRY, self.z[jj, ii] + self.h[jj, ii], ec)     # 젖은 이웃만(마른 칸의 바닥은 수면이 아니다)
        ex = (e(j, np.minimum(i + 1, nx - 1)) - e(j, np.maximum(i - 1, 0))) / (2 * self.cell)
        ey = (e(np.minimum(j + 1, ny - 1), i) - e(np.maximum(j - 1, 0), i)) / (2 * self.cell)
        return ec, h, u, v, ex, ey

    # ---- 갱신 ----
    def step(self, dt_total):
        """dt_total 동안 CFL 부분 스텝으로 적분한다. 장부: 경계로 나간 양만 바깥 계정으로(칸 사이 이동은 닫힘)."""
        self.outflow = 0.0
        if self.box is None: return 0
        ny, nx = self.h.shape; b0, b1, c0, c1 = self.box; bs = (slice(b0, b1), slice(c0, c1))
        hb = self.h[bs]; hs = np.maximum(hb, H_DRY); vmax = float((np.sqrt(self.hu[bs] ** 2 + self.hv[bs] ** 2) / hs + 2 * np.sqrt(G * hb)).max())
        m = 2 + int(np.ceil(vmax * dt_total / self.cell))          # 이 갱신 동안 물이 닿을 수 있는 칸 수(마른 바닥 앞머리 속도 u + 2c)
        j0, j1 = max(b0 - m, 0), min(b1 + m, ny); i0, i1 = max(c0 - m, 0), min(c1 + m, nx)
        sl = (slice(j0, j1), slice(i0, i1)); edges = (j0 == 0, j1 == ny, i0 == 0, i1 == nx)
        h, hu, hv, z = self.h[sl].copy(), self.hu[sl].copy(), self.hv[sl].copy(), self.z[sl]
        n, out = _core.swe_step(h, hu, hv, np.ascontiguousarray(z), self.cell, self.n_man, dt_total, edges, CFL)
        neg = h < 0
        if neg.any():                                      # 반올림 음수(장부 규칙 A13: 반올림 계정에)
            r = float(-h[neg].sum()) * RHO * self.cell ** 2; h[neg] = 0.0; self.led.absorb_rounding(self.ACCOUNT, r)
        self.h[sl], self.hu[sl], self.hv[sl] = h, hu, hv
        J, I = np.nonzero(h > 0); self.box = None if len(J) == 0 else (j0 + int(J.min()), j0 + int(J.max()) + 1, i0 + int(I.min()), i0 + int(I.max()) + 1)
        self.outflow = out * RHO
        d = self.led[self.ACCOUNT] - self.mass()
        if abs(d - self.outflow) > 1e-9 * max(self.led[self.ACCOUNT], 1e-6):
            raise RuntimeError(f'surface water: array change {d} != boundary outflow {self.outflow}')
        if d > 0: self.led.transfer(self.ACCOUNT, ('external', 'world'), d)
        elif d < 0: self.led.transfer(('external', 'world'), self.ACCOUNT, -d)
        return n

    def state(self): return dict(h=self.h.copy(), hu=self.hu.copy(), hv=self.hv.copy(), ice=self.ice.copy(), snow=self.snow.copy())
    def load(self, st):
        self.h, self.hu, self.hv = st['h'].copy(), st['hu'].copy(), st['hv'].copy(); self.reset_box()
        self.ice = st['ice'].copy() if 'ice' in st else np.zeros_like(self.h); self.ice_kg = float(self.ice.sum())
        self.snow = st['snow'].copy() if 'snow' in st else np.zeros_like(self.h); self.snow_kg = float(self.snow.sum())


class Water:
    """세계의 물(물리 프로세스, 40 ms마다): 지표수 격자, 샘, 물에 닿은 몸체의 부력·항력 평면(코어가 스텝마다 건다, F02).
    지형 칸 가운데 표본(0.5 m 지형의 홀수 번째)을 바닥으로 쓴다. 물이 5 mm 넘게 차오른 칸 위의 잠든 몸체는 깨운다."""
    PERIOD_S = 0.04
    CD, CD_ROT = 0.5, 0.01         # Jolt 항력 계수(경계 상자 투영 면적 기준, 어림)
    WET = 1e-3                     # 몸체 아래 수심이 이보다 얕으면 부력 평면을 주지 않는다(m)
    WAKE = 5e-3

    def __init__(self, world, H=None, origin=None):
        self.w = world; H = np.asarray(world.H if H is None else H, float); origin = world.origin if origin is None else origin
        self.surf = SurfaceWater(world.ledger, H[1::2, 1::2], 1.0, tuple(np.asarray(origin) - 64.0))
        self.springs = []          # (x, y, kg/s): 바깥 계정에서 들어온다
        self.fluid = (np.zeros(0, np.uint32), np.zeros((0, 12), np.float32))
        self.h_prev = self.surf.h.copy(); self._shown = np.zeros_like(self.surf.h); self._shown_box = None
        from .soil import Soil
        from .container import Containers
        self.soil = Soil(world, self.surf); self.containers = Containers(world, self); self._crows = []; self._cmesh = np.zeros((0, 9), np.float32)

    def add_spring(self, x, y, kg_s): self.springs.append((float(x), float(y), float(kg_s)))

    def fill(self, level, mask=None, src=('external', 'world')):
        """mask 칸(없으면 전부)을 수면 level까지 채운다(장면 만들기: 웅덩이). src 계정에서 이체."""
        s = self.surf; m = np.ones_like(s.h, bool) if mask is None else mask
        add = np.where(m, np.maximum(level - s.z - s.h, 0.0), 0.0); kg = float(add.sum()) * RHO * s.cell ** 2
        if kg > 0: self.w.ledger.transfer(src, s.ACCOUNT, kg); s.h += add; s.reset_box()
        self.h_prev = s.h.copy()

    SOIL_TICKS = 500                # 토양 버킷은 1초마다(느린 과정)

    def tick(self, tick):
        w = self.w; dt = self.PERIOD_S
        if tick % self.SOIL_TICKS == 0 and w.chunks.detail_here():
            self.soil.step(self.SOIL_TICKS * 0.002); w.plants.wet_tick()
        for x, y, q in self.springs: self.surf.add(x, y, q * dt, ('external', 'world'))
        self._crows = self.containers.step(dt)                       # 용기 먼저: 넘친 물이 이번 지표수 갱신에 들어간다
        b_old = self.surf.box; self.surf.step(dt); self._wake(b_old)
        self._side_rows = [wat.side_tick(dt) for wat in w.side_waters()]     # 곁 창(A94): 고인 물 흐름과 부력
        self.couple()

    def side_tick(self, dt):
        """곁 창의 물(A94): 고인 물 흐름·깨우기를 첫 창과 같은 40 ms로 하고 부력 평면 행을 돌려준다(코어에는 첫 창 물이 한 번에 넣는다).
        흙은 보관 청크처럼 한 시간마다(_dormant_hour). 샘(물길, A101)도 흐른다. 용기는 첫 창 물만 갖는다."""
        for x, y, q in self.springs: self.surf.add(x, y, q * dt, ('external', 'world'))
        b_old = self.surf.box; self.surf.step(dt); self._wake(b_old)
        return self._surface_rows(self.surf, (np.zeros(0, np.uint32), np.zeros((0, 12), np.float32)))

    def _wake(self, b_old):
        w = self.w; s = self.surf
        if s.box is not None:
            j0, j1, i0, i1 = s.box if b_old is None else (min(s.box[0], b_old[0]), max(s.box[1], b_old[1]), min(s.box[2], b_old[2]), max(s.box[3], b_old[3]))
            sl = (slice(j0, j1), slice(i0, i1)); rise = s.h[sl] - self.h_prev[sl] > self.WAKE
            if rise.any():
                J, I = np.nonzero(rise); c = s.cell; o = s.o; J = J + j0; I = I + i0
                z = s.z[J, I]; top = z + s.h[J, I]
                w.core.activate_box(np.array([o[0] + I.min() * c, o[1] + J.min() * c, z.min() - 0.5]), np.array([o[0] + (I.max() + 1) * c, o[1] + (J.max() + 1) * c, top.max() + 0.5]))
            self.h_prev[sl] = s.h[sl]

    def couple(self):
        """깨어 있는 물체 몸체 가운데 젖은 칸 위에 있는 것에 수면 평면을 준다(개체 몸은 뺀다: shortcut, 걸어 들어가도 물이 몸을 밀지 않는다)."""
        w = self.w
        none = (np.zeros(0, np.uint32), np.zeros((0, 12), np.float32)); s = self.surf
        if self._crows:                                              # 용기 속 몸체는 용기 수위 평면(지표수보다 먼저)
            ids0, P0 = self._surface_rows(s, none)
            rows = {int(b): r for b, r in zip(ids0, P0)}
            for b, r in self._crows: rows[int(b)] = np.array([*r, RHO, self.CD, self.CD_ROT], np.float32)
            k = sorted(rows); self._set(np.array(k, np.uint32), np.array([rows[b] for b in k], np.float32).reshape(-1, 12)); return
        self._set(*self._surface_rows(s, none))

    def _surface_rows(self, s, none):
        w = self.w
        if s.box is None: return none
        ids = w.core.active_ids(); ids = ids[w.slot_obj[ids & 0x7FFFFF] >= 0]        # 물체 몸체만(개체 몸·지형 제외. 정적 몸체는 깨어 있지 않다)
        if len(ids) == 0: return none
        X = w.core.poses64(ids)[:, :3]; c = s.cell
        lo = s.o + np.array([s.box[2], s.box[0]]) * c - 1.0; hi = s.o + np.array([s.box[3], s.box[1]]) * c + 1.0
        inb = (X[:, 0] > lo[0]) & (X[:, 0] < hi[0]) & (X[:, 1] > lo[1]) & (X[:, 1] < hi[1])
        if not inb.any(): return none
        ids, X = ids[inb], X[inb]
        eta, h, u, v, ex, ey = self.surf.surface(X[:, 0], X[:, 1])
        keep = (h > self.WET) & (X[:, 2] - 2.0 < eta)          # 몸 원점이 수면 2 m 위보다 낮은 것(정확한 잠김은 Jolt가 형상으로)
        n = np.stack([-ex, -ey, np.ones_like(ex)], 1); n /= np.linalg.norm(n, axis=1, keepdims=True)
        P = np.concatenate([np.stack([X[:, 0], X[:, 1], eta], 1), n, np.stack([u, v, np.zeros_like(u)], 1),
                            np.full((len(ids), 1), RHO), np.full((len(ids), 1), self.CD), np.full((len(ids), 1), self.CD_ROT)], 1).astype(np.float32)
        return ids[keep], P[keep]

    SHOW = 2e-3          # 이보다 얕은 칸은 그리지 않는다(젖은 흙). 수면이 이만큼 바뀌면 다시 보낸다

    def mesh(self, force=False):
        """보이는 수면(이 창과 곁 창들, A94). 어느 창도 바뀌지 않았으면 None."""
        parts = [self] + list(self.w.side_waters()) if self is self.w.water else [self]
        new = [p._mesh_own(force) for p in parts]
        if not force and all(m is None for m in new): return None
        for p, m in zip(parts, new):
            if m is not None: p._last_mesh = m
        out = [getattr(p, '_last_mesh', None) for p in parts]; out = [m for m in out if m is not None and len(m)]
        return np.concatenate(out).astype(np.float32) if out else np.zeros((0, 9), np.float32)

    def _mesh_own(self, force=False):
        """보이는 수면(세계 좌표 삼각형, 칸마다 수면 높이의 네모 두 개). 앞에 보낸 것과 수심 2 mm 넘게 다른 칸이 없으면 None.
        shortcut: 칸마다 평평한 계단 수면이다(꼭짓점을 이웃과 맞추지 않음). 흐르는 물결이 보이지 않는다"""
        s = self.surf; cm = self.containers.mesh()
        cchg = cm.shape != self._cmesh.shape or (len(cm) and np.abs(cm - self._cmesh).max() > self.SHOW)
        if cchg: self._cmesh = cm
        boxes = [b for b in (s.box, self._shown_box) if b is not None]
        if not boxes: return None if not (force or cchg) else cm
        j0, j1, i0, i1 = min(b[0] for b in boxes), max(b[1] for b in boxes), min(b[2] for b in boxes), max(b[3] for b in boxes)
        sl = (slice(j0, j1), slice(i0, i1)); show = s.h[sl] > self.SHOW; old = self._shown[sl]
        if not force and not cchg and (show == (old > self.SHOW)).all() and np.abs(s.h[sl] - old)[show].max(initial=0) <= self.SHOW: return None
        self._shown[:] = 0; self._shown[sl] = s.h[sl]; self._shown_box = s.box
        J, I = np.nonzero(show); J = J + j0; I = I + i0; c = s.cell
        if len(J) == 0: return cm
        x0 = s.o[0] + I * c; y0 = s.o[1] + J * c; z = s.z[J, I] + s.h[J, I]
        a = np.stack([x0, y0, z], 1); b = np.stack([x0 + c, y0, z], 1); d = np.stack([x0, y0 + c, z], 1); e = np.stack([x0 + c, y0 + c, z], 1)
        return np.concatenate([np.concatenate([a, b, e], 1), np.concatenate([a, e, d], 1), cm]).astype(np.float32)

    SNOW_RHO = 250.0     # 쌓인 눈 밀도(가라앉은 눈 200~300 kg/m³): 그리는 두께만 정한다

    def snow_mesh(self, force=False):
        """눈 덮인 마른 칸(물 환산 1 mm 넘게)의 눈 윗면: 칸 둘레 지형 표본 + 눈 두께로 삼각형 넷(땅을 따른다). 두께가 1 cm 넘게 바뀐 칸이 없으면 None."""
        s = self.surf; old = getattr(self, '_snow_shown', None)
        if not force and s.snow_kg <= 0 and old is None: return None                   # 눈이 없으면 배열을 만들지 않는다(40 ms마다 불린다)
        A = s.cell ** 2; d = np.where((s.snow > 1e-3 * RHO * A) & (s.h <= self.SHOW), s.snow / (self.SNOW_RHO * A), 0.0)
        if not force and (old is None and not d.any() or old is not None and ((old > 0) == (d > 0)).all() and np.abs(d - old).max() <= 0.01): return None
        self._snow_shown = d if d.any() else None; J, I = np.nonzero(d > 0)
        if not len(J): return np.zeros((0, 9), np.float32)
        H = np.asarray(self.w.H, float) if s is self.w.water.surf else None
        if H is None or H.shape[0] != 2 * s.h.shape[0] + 1: return np.zeros((0, 9), np.float32)   # shortcut: 보관·곁 창의 눈은 그리지 않는다
        c = s.cell; ice = s.ice[J, I] / (917.0 * A); dz = d[J, I] + ice + 1e-3
        def P(dj, di): return np.stack([s.o[0] + (I + di / 2) * c, s.o[1] + (J + dj / 2) * c, H[2 * J + dj, 2 * I + di] + dz], 1)
        m, ring = P(1, 1), [P(0, 0), P(0, 2), P(2, 2), P(2, 0)]
        return np.concatenate([np.concatenate([m, ring[k], ring[(k + 1) % 4]], 1) for k in range(4)]).astype(np.float32)

    def _set(self, ids, P):
        side = [r for r in getattr(self, '_side_rows', []) if len(r[0])]
        if side:                                                     # 곁 창 행(다른 창의 몸체라 겹치지 않는다. 겹치면 첫 창이 이긴다)
            ids2 = np.concatenate([r[0] for r in side]); P2 = np.concatenate([r[1] for r in side]); keep = ~np.isin(ids2, ids)
            ids = np.concatenate([ids, ids2[keep]]).astype(np.uint32); P = np.concatenate([P, P2[keep]]).astype(np.float32); o = np.argsort(ids); ids, P = ids[o], P[o]
        if len(ids) == 0 and len(self.fluid[0]) == 0: return          # 비어 있던 것을 다시 비우지 않는다(코어 호출 한 번에 약 0.1 ms)
        self.fluid = (ids, P); self.w.core.set_fluid(ids, P)

    def check(self):
        a, b = self.surf.mass(), self.w.ledger[self.surf.ACCOUNT]
        if abs(a - b) > 1e-9 * max(abs(b), 1e-6): raise RuntimeError(f'surface water array {a} != ledger {b}')
        self.soil.check()
        for k in self.containers.c:
            if self.w.ledger[self.containers.account(k)] < 0: raise RuntimeError('negative container water')

    def state(self): return dict(surf=self.surf.state(), springs=list(self.springs), fluid=(self.fluid[0].copy(), self.fluid[1].copy()), h_prev=self.h_prev.copy(), soil=self.soil.state(), containers=self.containers.state(), crows=list(self._crows))

    def load(self, st):
        self.surf.load(st['surf']); self.springs = list(st['springs']); self.h_prev = st['h_prev'].copy(); self.soil.load(st['soil']); self.containers.load(st['containers']); self._crows = list(st['crows']); self._set(*st['fluid'])
