"""8 km 세계의 집계 청크(ARCHITECTURE 6.3·6.4절, W02·G02 '먼 지역은 집계'·F03, 위임 결정 A73).
64 × 64 청크(128 m). 청크 (0, 0)은 원점 둘레(−64~64 m)라 지금 상세 세계(지형·흙·물 격자) 하나와 꼭 겹친다(상세 청크는 집계 계산에서 뺀다).
청크마다: 평균 높이(시드 큰 규모 지형), 흙 물 깊이(뿌리층 버킷), 흙 질소, 고인 물 깊이, 야생 식생 생체량(마른 물질 kg/m²). 모두 배열 한 번에 한 시간 스텝.
- 날씨·해는 세계에 하나(Sky). 기온은 높이에 따라 −6.5 K/km.
- 흙 버킷: 상세 흙(soil.py)과 같은 식(침투 능력, 포장 용수량 위 배수 하루, 증발 = PET × β)을 한 시간 dt로.
- 고인 물: 한 시간에 칸 물의 FLOW 몫이 가장 낮은 이웃 청크(8방향)로 흐른다. 낮은 이웃이 없으면 고인 채 스민다. 세계 끝 밖으로 나간 물은 바깥 계정.
- 식생: 빛 이용 효율(식물 모듈과 같은 꼴) × 온도 베타 × 물(β) × 질소. 증산·합성 물은 흙에서, 탄소는 대기에서. 생체량은 1년 시간 상수로 썩어
  질소는 흙으로, 나머지는 대기·수증기(바깥)로 돌아간다.
- 장부: 배열마다 계정 하나(배열 합 = 계정, 6.1절). 방문 순서와 무관하다(모든 칸을 이전 값에서 한꺼번에).
shortcut: 비는 모든 청크에 같다(지형성 강수 없음). 지하수는 돌아오지 않는다. 고인 물 흐름은 한 시간 한 칸(빠른 강물이 없다). 불·동물 집계는 없다."""
import numpy as np
from ..m_matter import materials
from ..f_fluids.soil import DDF, T_F

N = 64; SIZE = 128.0; HALF = N // 2           # 청크 번호 i, j = −32..31, 가운데 = 128·i
RHO = 1000.0; H = 3600.0
VEG = dict(rue=1.0e-3, wue=3e-3, sla=15.0, f_leaf=0.4, k_ext=0.5, T_base=4.0, T_opt=22.0, T_max=38.0, n_frac=0.015, tau=365 * 86400.0, B0=0.3)
# 야생 풀·관목 섞임(사전 지식 어림, 미검증): RUE 1.0 g/MJ PAR, 증산 효율 3 g/kg, 비엽면적 15 m²/kg(잎 몫 0.4), 소광 0.5, 온도 4/22/38 °C, 질소 1.5%, 썩는 시간 상수 1년(풀·관목 섞임), 처음 0.3 kg/m²
FLOW = 0.5
FIRE = dict(beta_dry=0.2, rh_dry=0.5, fuel_min=0.1, burn=0.8, spread=0.1, rain_out=0.5e-3 / 3600, hold=72, soak=5e-3 / 3600)
# 불 집계(A87): 불씨는 지나가는 앞머리다. 흙 수분 비율 β < 0.2, 상대 습도 < 0.5, 비 없음, 식생 ≥ 0.1 kg/m²(불 날씨)인 청크에 번개가 치면 붙고,
# 번개는 식생 ≥ 0.1 kg/m²인 청크에 불씨를 남기고(최대 72시간 연기만 낸다, 센 비 5 mm/h면 꺼진다) 불 날씨가 오면 붙는다(잠복 불, holdover fire).
# 붙은 청크는 그 한 시간에 식생의 80%를 태우고 꺼진다. 같은 시간 불 날씨인 이웃(8방향)마다 10%로 옮는다(한 시간 한 칸 128 m, 초지 불 번짐보다 느리다). 어림·미검증
HERB = dict(cmax=0.05 / 86400, K=0.2, eff=0.3, resp=0.01 / 86400, mort=0.0005 / 86400, H0=0.002)
# 초식 동물 집계(G04·W02, A80): 하루 최대 섭식 = 몸 질량의 5%(포화 상수 0.2 kg/m² 식생), 동화 30%(나머지는 똥: 질소는 흙, 나머지는 대기),
# 호흡 하루 1%, 죽음 하루 0.05%(사체 부패는 바로 대기로, 속도 과정). 처음 0.002 kg/m²(20 kg/ha). 사전 지식 어림, 미검증


def beta_T(T, lo, op, hi):
    a = (hi - op) / (op - lo); x = np.clip((T - lo) / (op - lo), 0, None); y = np.clip((hi - T) / (hi - op), 0, None)
    return np.where((T > lo) & (T < hi), x * y ** a, 0.0)


from functools import lru_cache


@lru_cache(maxsize=8)
def elevation(seed, relief=False):
    """청크 가운데 높이(m): 큰 규모 잡음 몇 겹, 원점 청크 0(지금 야영지 지형과 잇는다). 반경 1 km 안은 줄여 평평하게.
    relief(자연 세계, A98): 원점 2 km 밖에 산맥을 더한다(격자 값 잡음의 능선 네 겹 × 산맥 띠 잡음, 최고 약 1 km, 2~3.5 km에서 0 → 1로 커진다).
    캐시한 배열이라 고치지 않는다(읽기만)."""
    rng = np.random.default_rng([seed, 73])
    c = (np.arange(N) - HALF) * SIZE; X, Y = np.meshgrid(c, c)            # 행 = y
    z = np.zeros_like(X)
    for L, A in ((4000.0, 60.0), (1500.0, 25.0), (600.0, 8.0)):
        k = rng.uniform(0.8, 1.25, 2); ph = rng.uniform(0, 2 * np.pi, 3)
        z += A * np.sin(X / (L * k[0]) + ph[0]) * np.cos(Y / (L * k[1]) + ph[1]) + 0.5 * A * np.sin((X + Y) / L + ph[2])
    z -= z[HALF, HALF]; z *= np.clip(np.hypot(X, Y) / 1000.0, 0, 1) ** 2
    if relief:
        r2 = np.random.default_rng([seed, 74])
        def vnoise(L):                                                       # 격자 값 잡음(간격 L m, smoothstep 보간): 방향이 없는 무늬
            n = int(np.ceil(N * SIZE / L)) + 3; G = r2.uniform(0, 1, (n, n)); off = r2.uniform(0, L, 2)
            u = (X - X.min() + off[0]) / L; v = (Y - Y.min() + off[1]) / L; i = np.floor(u).astype(int); j = np.floor(v).astype(int)
            fu = u - i; fv = v - j; fu = fu * fu * (3 - 2 * fu); fv = fv * fv * (3 - 2 * fv)
            return (G[j, i] * (1 - fu) * (1 - fv) + G[j, i + 1] * fu * (1 - fv) + G[j + 1, i] * (1 - fu) * fv + G[j + 1, i + 1] * fu * fv)
        band = vnoise(3000.0); mask = np.clip((band - 0.45) / 0.25, 0, 1) ** 1.5         # 산맥이 있는 곳
        M = sum(A * (1 - np.abs(2 * vnoise(L) - 1)) ** 2 for L, A in ((1600.0, 0.55), (800.0, 0.27), (400.0, 0.13), (200.0, 0.05)))   # 능선 잡음 네 겹
        ramp = np.clip((np.hypot(X, Y) - 2000.0) / 1500.0, 0, 1)
        z = z + 1100.0 * mask * ramp * M
    z.setflags(write=False)
    return z


def down(z):
    """청크마다 물이 흐를 가장 낮은 이웃(8방향, 높이 차/거리 최대, 평탄 번호 j·N + i). 없으면 −1. 세계 끝 밖은 −2(그쪽이 낮다고 본다: 열린 경계)."""
    best = np.zeros((N, N)); tgt = np.full((N, N), -1, np.int64)
    for dj in (-1, 0, 1):
        for di in (-1, 0, 1):
            if not (di or dj): continue
            d = SIZE * np.hypot(di, dj); jj = np.arange(N)[:, None] + dj; ii = np.arange(N)[None, :] + di
            inside = (jj >= 0) & (jj < N) & (ii >= 0) & (ii < N)
            zn = np.where(inside, z[np.clip(jj, 0, N - 1), np.clip(ii, 0, N - 1)], z - 1.0)      # 밖은 1 m 낮다
            s = (z - zn) / d; take = s > best; best = np.where(take, s, best)
            tgt = np.where(take, np.where(inside, np.clip(jj, 0, N - 1) * N + np.clip(ii, 0, N - 1), -2), tgt)
    return tgt


class Chunks:
    SOIL, SURF, VEGA, NIT, HERBA = ('chunk', 'soil'), ('chunk', 'surface'), ('chunk', 'veg'), ('chunk', 'N'), ('chunk', 'herb')

    def __init__(self, world, theta0=0.2):
        m = materials.get('soil'); self.w = world
        self.depth, self.por, self.fc, self.wp, self.Ks = m['bucket_depth'], m['porosity'], m['field_capacity'], m['wilting'], m['Ks']
        self.A = SIZE * SIZE; self.z = elevation(world.seed, getattr(world, 'relief', False))
        self.S = np.full((N, N), theta0 * self.depth); self.W = np.zeros((N, N)); self.B = np.full((N, N), VEG['B0']); self.Nk = np.full((N, N), m['nitrogen']); self.Hb = np.full((N, N), HERB['H0']); self.Sn = np.zeros((N, N)); self.burning = np.zeros((N, N), bool); self.smolder = np.zeros((N, N), np.int32); self.fires = 0; self.hour_n = 0
        ci, cj = world.detail_chunk; self.home = (cj + HALF, ci + HALF)              # 상세 창 청크(행 = y)
        self.detail = np.zeros((N, N), bool); self.detail[self.home] = True     # 상세 청크(집계 값을 쓰지 않는다)
        self._down()
        L = world.ledger
        ms = self.mass()
        for acc, v in ((self.SOIL, ms['soil']), (self.SURF, ms['surf']), (self.VEGA, ms['veg']), (self.NIT, ms['N']), (self.HERBA, ms['herb'])):
            if acc not in L.index: L.open(acc, float(v))

    def detail_here(self): return bool(self.detail[self.home])          # 상세 창 청크가 상세 단계인가

    def kg(self, depth): return float(np.sum(np.where(self.detail, 0.0, depth))) * self.A * RHO

    def _down(self):
        self.tgt = down(self.z)

    def mass(self):
        m = ~self.detail; a = self.A
        return dict(soil=float(self.S[m].sum()) * a * RHO, surf=float((self.W[m] + self.Sn[m]).sum()) * a * RHO, veg=float(self.B[m].sum()) * a, N=float(self.Nk[m].sum()) * a, herb=float(self.Hb[m].sum()) * a)

    def hourly(self, wx, dt=H):
        """한 시간(wx: Sky.hour). 장부 이체는 배열 합으로(계정마다 몇 번)."""
        L = self.w.ledger; A = self.A; m = ~self.detail; S, W, B, Nk = self.S.copy(), self.W.copy(), self.B.copy(), self.Nk.copy()
        ext, atm = ('external', 'world'), ('external', 'atmosphere')
        def kgm(x): return float(np.sum(np.where(m, x, 0.0))) * A * RHO
        # 눈(A92): 청크 기온(기온 감률 6.5 K/km)이 0 °C 밑이면 내린 물이 눈으로 쌓이고, 위면 도일 법으로 녹아 비처럼 든다(상세 흙 soil.py와 같은 DDF)
        Tc = wx['T'] - 0.0065 * self.z; Sn = self.Sn.copy(); r0 = wx['rain'] * dt
        melt = np.where(m & (Tc > T_F), np.minimum(Sn, DDF * np.maximum(Tc - T_F, 0.0) * dt), 0.0); Sn -= melt
        cold = m & (Tc < T_F); fall = np.where(cold, r0, 0.0)
        if r0 > 0 and cold.any(): L.transfer(ext, self.SURF, kgm(fall)); Sn += fall
        # 비(와 녹은 눈): 흙이 먼저 받고 넘친 것은 고인 물
        room = np.maximum(self.por * self.depth - S, 0.0); cap = np.minimum(self.Ks * dt, room)
        r = np.where(cold, 0.0, r0) + melt; into = np.minimum(r, cap); over = r - into
        if r0 > 0 and not cold.any() and not melt.any():
            L.transfer(ext, self.SOIL, kgm(into)); L.transfer(ext, self.SURF, kgm(over)); S += np.where(m, into, 0); W += np.where(m, over, 0); cap -= into
        elif (r > 0).any():                                                            # 비는 바깥에서, 녹은 눈은 같은 계정(SURF)에서 온다: 모두 SURF로 넣고 흙이 받는다
            L.transfer(ext, self.SURF, kgm(r - melt)); L.transfer(self.SURF, self.SOIL, kgm(into)); S += np.where(m, into, 0); W += np.where(m, over, 0); cap -= into
        self.Sn = Sn
        inf = np.where(m, np.minimum(W, cap), 0.0)                                    # 고인 물이 스민다
        if inf.any(): L.transfer(self.SURF, self.SOIL, kgm(inf)); W -= inf; S += inf
        # 고인 물 흐름(이전 값에서 한꺼번에)
        out = np.where(m & (self.tgt != -1), FLOW * W, 0.0); W -= out
        flat = self.tgt.ravel(); o = out.ravel(); inside = flat >= 0
        gain = np.bincount(flat[inside], weights=o[inside], minlength=N * N).reshape(N, N)
        W += np.where(m, gain, 0.0)                                                   # 세계 밖, 상세 청크로 가는 물은 바깥(shortcut: 상세 격자에 넣지 않는다)
        lost = L[self.SURF] - kgm(W) - kgm(self.Sn)                                                  # 나간 양 = 장부 − 배열(지표수 모듈과 같은 방법, 반올림까지 닫힌다)
        if lost > 0: L.transfer(self.SURF, ext, min(lost, L[self.SURF]))
        elif lost < 0: L.absorb_rounding(self.SURF, -lost)
        # 배수(포장 용수량 위, 하루)
        dr = np.where(m, np.maximum(S - self.fc * self.depth, 0.0) * (1 - np.exp(-dt / 86400.0)), 0.0)
        if dr.any(): L.transfer(self.SOIL, ('water', 'ground'), kgm(dr)); S -= dr
        # 식생: 빛 × 온도 × 물 × 질소
        v = VEG; T = wx['T'] - 273.15 - 0.0065 * self.z; s = wx['sun']
        beta = np.clip((S / self.depth - self.wp) / (self.fc - self.wp), 0.0, 1.0)
        par = 0.5 * float(s['ghi']); f_int = 1 - np.exp(-v['k_ext'] * v['sla'] * v['f_leaf'] * B)
        g = v['rue'] * par * f_int * dt / 1e6 * beta_T(T, v['T_base'], v['T_opt'], v['T_max']) * beta    # kg/m²
        per = 1.0 / v['wue'] + 0.6                                                    # 물 kg / 마른 물질 kg
        g = np.minimum(g, np.maximum(S - self.wp * self.depth, 0.0) * RHO / per)       # 위조점 위의 물만
        g = np.where(m, np.minimum(g, Nk / v['n_frac']), 0.0)
        if g.any():
            wat = g * per / RHO; S -= wat; tot = float(g.sum()) * A
            L.transfer(self.SOIL, atm, float(wat.sum()) * A * RHO - 0.6 * tot)          # 증산(수증기는 바깥 대기로)
            L.transfer(self.SOIL, self.VEGA, 0.6 * tot); L.transfer(atm, self.VEGA, 0.4 * tot)
            nn = g * v['n_frac']; L.transfer(self.NIT, self.VEGA, float(nn.sum()) * A); Nk -= nn; B += g + nn
        # 썩음: 질소는 흙으로, 나머지는 대기로
        dec = np.where(m, B * (1 - np.exp(-dt / v['tau'])), 0.0)
        if dec.any():
            nb = dec * v['n_frac'] / (1 + v['n_frac']); L.transfer(self.VEGA, self.NIT, float(nb.sum()) * A); L.transfer(self.VEGA, atm, float((dec - nb).sum()) * A)
            B -= dec; Nk += nb
        # 초식 동물(G04): 섭식(포화), 동화, 똥(질소는 흙), 호흡·죽음(대기)
        h = HERB; Hb = self.Hb.copy()
        eat = np.where(m, np.minimum(h['cmax'] * Hb * B / (B + h['K']) * dt, B), 0.0)
        if eat.any():
            nf = v['n_frac'] / (1 + v['n_frac']); asm = h['eff'] * eat; dung = eat - asm; dn = dung * nf
            L.transfer(self.VEGA, self.HERBA, float(asm.sum()) * A); L.transfer(self.VEGA, self.NIT, float(dn.sum()) * A); L.transfer(self.VEGA, atm, float((dung - dn).sum()) * A)
            B -= eat; Hb += asm; Nk += dn
        loss = np.where(m, Hb * (1 - np.exp(-(h['resp'] + h['mort']) * dt)), 0.0)
        if loss.any(): L.transfer(self.HERBA, atm, float(loss.sum()) * A); Hb -= loss
        self.Hb = np.maximum(Hb, 0.0)
        # 번개와 불(A87): 번개는 (시드, 시각, 청크) 해시로 정한다(방문 순서 무관)
        f = FIRE; self.hour_n += 1; burn = self.burning & m
        if wx.get('lightning', 0.0) > 0 or burn.any() or self.smolder.any():
            from .sky import _u
            ids = np.arange(N * N).reshape(N, N); key = self.hour_n * N * N + ids
            dry = m & (self.Sn <= 0) & (beta < f['beta_dry']) & (B >= f['fuel_min']) & (wx['rain'] <= f['rain_out']) & (wx.get('rh', 0.0) < f['rh_dry'])
            strike = _u(self.w.seed, 7, key) < wx.get('lightning', 0.0) * (SIZE * SIZE / 1e6)
            sm = np.where(m & strike & (B >= f['fuel_min']), f['hold'], np.maximum(self.smolder - 1, 0))   # 불씨(잠복 불)
            if wx['rain'] > f['soak']: sm[:] = 0
            new = dry & (sm > 0) & ~burn; sm[new] = 0; self.smolder = sm.astype(np.int32); self.fires += int(new.sum())
            nb = np.zeros((N, N), bool)
            for dj in (-1, 0, 1):
                for di in (-1, 0, 1):
                    if di or dj: nb |= np.roll(np.roll(burn, dj, 0), di, 1) & ~_edge(dj, di)
            spread = dry & nb & ~burn & (_u(self.w.seed, 8, key) < f['spread'])
            burn = (new | spread) & m                                               # 지난 시간 탄 청크는 꺼졌다(앞머리)
            fuel = np.where(burn, f['burn'] * B, 0.0)
            if fuel.any():
                nb_ = fuel * v['n_frac'] / (1 + v['n_frac']); L.transfer(self.VEGA, self.NIT, float(nb_.sum()) * A); L.transfer(self.VEGA, atm, float((fuel - nb_).sum()) * A)
                B -= fuel; Nk += nb_
        self.burning = burn
        # 증발(흙 β, 고인 물 PET)
        ev = np.where(m, np.minimum(wx['pet'] * dt * beta, S), 0.0); ew = np.where(m, np.minimum(wx['pet'] * dt, W), 0.0)
        if ev.any(): L.transfer(self.SOIL, atm, kgm(ev)); S -= ev
        if ew.any(): L.transfer(self.SURF, atm, kgm(ew)); W -= ew
        self.S, self.W, self.B, self.Nk = np.maximum(S, 0.0), np.maximum(W, 0.0), np.maximum(B, 0.0), np.maximum(Nk, 0.0)

    def far_mesh(self, drop=2.0):
        """먼 경치(시각): 청크 가운데 높이의 64 × 64 격자를 drop만큼 내려(상세 지형이 덮는다) 식생·눈 색 단계로: [(삼각형, 색)]."""
        c = (np.arange(N) - HALF) * SIZE; X, Y = np.meshgrid(c, c); Z = self.z - drop
        P = np.stack([X, Y, Z], -1); a, b, d, e = P[:-1, :-1], P[:-1, 1:], P[1:, :-1], P[1:, 1:]
        T = np.concatenate([np.concatenate([a, b, e], -1).reshape(-1, 9), np.concatenate([a, e, d], -1).reshape(-1, 9)])
        q = lambda A: 0.25 * (A[:-1, :-1] + A[:-1, 1:] + A[1:, :-1] + A[1:, 1:])
        veg = np.tile(np.clip(q(self.B) / 0.6, 0, 1).ravel(), 2); sn = np.tile(q(self.Sn).ravel() > 0.002, 2)
        rock = np.tile(q(self.z).ravel() > 400.0, 2) & ~sn                          # 나무 한계선(350 m) 위 맨 바위(시각)
        lv = np.floor(veg * 3 + 0.5) / 3; out = []
        soil = np.array(materials.get('soil')['color'])
        for v in np.unique(lv):
            m = (lv == v) & ~sn & ~rock
            if m.any(): out.append((T[m].astype(np.float32), tuple(np.round(soil * (1 - 0.7 * v) + np.array([0.30, 0.42, 0.20]) * 0.7 * v, 3))))
        if sn.any(): out.append((T[sn].astype(np.float32), (0.93, 0.94, 0.96)))
        if rock.any(): out.append((T[rock].astype(np.float32), (0.50, 0.48, 0.46)))
        return out

    def map_rgb(self, detail=(), cam=None, px=8, streams=None, lakes=()):
        """세계 지도(행 = 북쪽 +y가 위): 높이 음영 + 식생 초록 + 고인 물 파랑 + 눈 흰색 + 불 빨강. detail: 상세·곁 창 청크 (i, j) 목록(노란 테두리),
        cam: 자유 시점 청크(흰 점). uint8 (64 px, 64 px, 3)."""
        z = self.z; gy, gx = np.gradient(z, SIZE); shade = np.clip(0.75 + 2.0 * (-gx - gy), 0.4, 1.1)
        t = (z - z.min()) / max(np.ptp(z), 1e-9)
        base = np.stack([0.55 + 0.25 * t, 0.50 + 0.2 * t, 0.40 + 0.15 * t], -1)
        veg = np.clip(self.B / 0.6, 0, 1)[..., None]; img = base * (1 - 0.6 * veg) + np.array([0.20, 0.45, 0.15]) * 0.6 * veg
        rock = np.clip((z - 350.0) / 150.0, 0, 1)[..., None]; img = img * (1 - rock) + np.array([0.55, 0.53, 0.50]) * rock
        img = img * shade[..., None]
        wat = np.clip(self.W / 0.01, 0, 1)[..., None]; img = img * (1 - wat) + np.array([0.15, 0.35, 0.75]) * wat
        sn = np.clip(self.Sn / 0.005, 0, 1)[..., None]; img = img * (1 - sn) + np.array([0.95, 0.96, 0.98]) * sn
        img[self.burning] = [0.9, 0.15, 0.05]
        img = np.repeat(np.repeat(np.clip(img, 0, 1), px, 0), px, 1)
        for st in streams or []:                                             # 물길(A96): 집수가 클수록 굵게
            P = st['P'] / SIZE * px + (HALF + 0.5) * px; r = 0 if st['acc'] < 150 else 1
            for a, b in zip(P[:-1], P[1:]):
                for t in np.linspace(0, 1, 6):
                    c, rr = (a + (b - a) * t).astype(int)
                    if 0 <= rr < N * px and 0 <= c < N * px: img[max(rr - r, 0):rr + r + 1, max(c - r, 0):c + r + 1] = [0.15, 0.35, 0.80]
        for (i, j) in lakes:                                                 # 웅덩이 청크(호수)
            r, c = (j + HALF) * px, (i + HALF) * px; img[r + 1:r + px - 1, c + 1:c + px - 1] = [0.15, 0.35, 0.80]
        for (i, j) in detail:
            r, c = (j + HALF) * px, (i + HALF) * px
            if 0 <= r < N * px and 0 <= c < N * px:
                img[r, c:c + px] = img[r + px - 1, c:c + px] = img[r:r + px, c] = img[r:r + px, c + px - 1] = [1.0, 0.85, 0.1]
        if cam is not None:
            r, c = (cam[1] + HALF) * px + px // 2, (cam[0] + HALF) * px + px // 2
            if 0 <= r < N * px and 0 <= c < N * px: img[max(r - 2, 0):r + 3, max(c - 2, 0):c + 3] = 1.0
        return (img[::-1] * 255).astype(np.uint8)

    def check(self):
        L = self.w.ledger; ms = self.mass()
        for acc, k in ((self.SOIL, 'soil'), (self.SURF, 'surf'), (self.VEGA, 'veg'), (self.NIT, 'N'), (self.HERBA, 'herb')):
            if abs(ms[k] - L[acc]) > 1e-9 * max(L[acc], 1.0): raise RuntimeError(f'chunk {k} array {ms[k]} != ledger {L[acc]}')
        for a in (self.S, self.W, self.B, self.Nk, self.Hb, self.Sn):
            if not np.isfinite(a).all() or a.min() < 0: raise RuntimeError('chunk array NaN/negative')

    def state(self): return dict(S=self.S.copy(), W=self.W.copy(), B=self.B.copy(), Nk=self.Nk.copy(), Hb=self.Hb.copy(), Sn=self.Sn.copy(), detail=self.detail.copy(), burning=self.burning.copy(), smolder=self.smolder.copy(), fires=self.fires, hour_n=self.hour_n)

    def load(self, st):
        self.S, self.W, self.B, self.Nk, self.Hb, self.detail = (st[k].copy() for k in ('S', 'W', 'B', 'Nk', 'Hb', 'detail'))
        self.Sn = st['Sn'].copy() if 'Sn' in st else np.zeros_like(self.S)
        self.burning = st['burning'].copy(); self.smolder = st['smolder'].copy(); self.fires = st['fires']; self.hour_n = st['hour_n']

    # ---- 상세 ↔ 집계 전환(청크 스트리밍의 장부 쪽, A74) ----
    def to_aggregate(self, w, ij=None, wat=None):
        """상세 청크의 흙 물·질소·고인 물(1 m 격자)을 청크 평균으로 합친다(장부 이체). 식물 기록이 있으면 거부한다(1 m 칸 수분이 그 식물의 몫이다).
        고인 물은 칸 바닥 높이와 무관하게 청크 평균 깊이가 된다(집계 칸 하나). 격자는 0이 된다."""
        j, i = ij or self.home; wat = wat or w.water; soil = wat.soil; s = wat.surf
        if not self.detail[j, i]: raise RuntimeError('chunk is already aggregate')
        org = np.array([(i - HALF) * SIZE, (j - HALF) * SIZE])
        if any(w.in_window((r['x'], r['y']), org) for r in w.plants.p.values()): raise RuntimeError('to_aggregate: plants in the detail chunk')
        if wat.springs or wat.containers.c: raise RuntimeError('to_aggregate: springs or containers in the detail chunk')   # 멈춘 격자에 물이 들어온다
        L = w.ledger; area = s.h.size * s.cell ** 2
        if abs(area - self.A) > 1e-9: raise RuntimeError('detail grid does not cover one chunk')
        for acc, dst, kg in ((soil.ACCOUNT, self.SOIL, soil.mass()), (soil.N_ACCOUNT, self.NIT, float(soil.N.sum())), (s.ACCOUNT, self.SURF, s.mass())):
            if kg > 0: L.transfer(acc, dst, kg)
        cA = RHO * s.cell ** 2
        self.S[j, i] = soil.S.mean(); self.Nk[j, i] = soil.N.sum() / self.A; self.W[j, i] = s.h.mean() + s.ice.sum() / (cA * s.h.size); self.Sn[j, i] = s.snow.sum() / (cA * s.h.size)   # shortcut: 얼음은 집계에서 물이 된다
        soil.S[:] = 0.0; soil.N[:] = 0.0; s.h[:] = 0.0; s.hu[:] = 0.0; s.hv[:] = 0.0; s.ice[:] = 0.0; s.snow[:] = 0.0; s.ice_kg = s.snow_kg = 0.0; s.reset_box(); wat.h_prev[:] = 0.0
        self.B[j, i] = 0.0; self.Hb[j, i] = 0.0; self.detail[j, i] = False                          # 야영지 청크에는 야생 식생이 없다(상세에서 식물은 개체 식물뿐)
        self._settle(w, ((self.mass()['soil'], self.SOIL), (self.mass()['N'], self.NIT), (self.mass()['surf'], self.SURF)))

    def to_detail(self, w, ij=None, wat=None):
        """집계 청크를 상세 격자로 되살린다: 흙 물·질소는 모든 칸에 청크 평균, 고인 물은 가장 낮은 칸부터 채운다(수면이 평평해진다).
        야생 식생은 개체 식물로 되살리지 않고 대기로 돌려보낸다(shortcut: 6단계 스트리밍에서 씨앗·풀 물체로 바꿀 자리)."""
        j, i = ij or self.home; wat = wat or w.water; soil = wat.soil; s = wat.surf; L = w.ledger
        if self.detail[j, i]: raise RuntimeError('chunk is already detail')
        n = soil.S.size; kgS = float(self.S[j, i]) * self.A * RHO; kgN = float(self.Nk[j, i]) * self.A; kgW = float(self.W[j, i]) * self.A * RHO; kgSn = float(self.Sn[j, i]) * self.A * RHO
        if kgS > 0: L.transfer(self.SOIL, soil.ACCOUNT, kgS)
        if kgN > 0: L.transfer(self.NIT, soil.N_ACCOUNT, kgN)
        soil.S[:] = self.S[j, i]; soil.N[:] = kgN / n
        if self.B[j, i] > 0: L.transfer(self.VEGA, ('external', 'atmosphere'), float(self.B[j, i]) * self.A)
        if self.Hb[j, i] > 0: L.transfer(self.HERBA, ('external', 'atmosphere'), float(self.Hb[j, i]) * self.A)   # shortcut: 집계 초식 동물을 개체 동물(G03)로 되살리지 않는다
        if kgW > 0: L.transfer(self.SURF, s.ACCOUNT, kgW); s.h[:] = _fill(s.z, kgW / (RHO * s.cell ** 2)); s.reset_box(); wat.h_prev[:] = s.h
        if kgSn > 0: L.transfer(self.SURF, s.ACCOUNT, kgSn); s.snow[:] = kgSn / n; s.snow_kg = float(s.snow.sum())
        self.S[j, i] = self.W[j, i] = self.B[j, i] = self.Nk[j, i] = self.Hb[j, i] = self.Sn[j, i] = 0.0; self.detail[j, i] = True
        self._settle(w, ((soil.mass(), soil.ACCOUNT), (float(soil.N.sum()), soil.N_ACCOUNT), (s.mass(), s.ACCOUNT)))

    @staticmethod
    def _settle(w, pairs):
        """평균·균등 분배의 반올림 차(배열 합 − 계정)를 반올림 계정과 맞춘다(A13 규칙, 닫힘 검사가 크기를 본다)."""
        L = w.ledger
        for arr_kg, acc in pairs:
            d = arr_kg - L[acc]
            if d > 0: L.absorb_rounding(acc, d)
            elif d < 0: L.transfer(acc, L.ROUNDING, -d)


def _edge(dj, di):
    """np.roll로 감겨 들어온 줄(세계 끝)을 가린다."""
    e = np.zeros((N, N), bool)
    if dj == 1: e[0, :] = True
    if dj == -1: e[-1, :] = True
    if di == 1: e[:, 0] = True
    if di == -1: e[:, -1] = True
    return e


def _fill(z, vol):
    """바닥 z(칸마다)에 부피 vol(칸 넓이 단위 깊이 합)을 가장 낮은 곳부터 채운 수심. 수면 높이를 이분법으로 찾는다."""
    lo, hi = float(z.min()), float(z.max()) + vol / z.size + 1.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if np.maximum(mid - z, 0).sum() > vol: hi = mid
        else: lo = mid
    h = np.maximum(lo - z, 0.0); tot = h.sum()
    return h * (vol / tot) if tot > 0 else h
