"""자연 채우기(W01·G02·M01 자원 분포, 위임 결정 A96): 상세 창이 처음 여는 청크에 시드로 정한 자연물을 둔다. `World(nature=True)`일 때만.
- 나무: 숲 잡음(세계 좌표, 수백 m 규모) × 청크 식생 생체량(집계 B, 0.3 kg/m²가 보통)으로 밀도를 정한다(최대 120그루/청크). 줄기는 움직이지 않는
  나무 8각 기둥(지름 16~44 cm, 높이 3~8 m, 땅에 30 cm 박힘), 수관은 그 위의 잎 덩이(재료 foliage, 볼록 껍질). 나무 둘레 2 m 안에 다른 나무가 없다.
- 땅의 물체(잠든 채 만든다): 나무 밑 죽은 가지(나무 막대 0~2개), 송진 덩이(나무의 15%), 돌(화강암·현무암·사암 자갈 2~15 cm, 돌밭 잡음에 따라
  150~400개), 큰 바위(움직이지 않는 0.4~1.2 m, 5~15개), 부싯돌 덩이(부싯돌 잡음이 높은 청크에 10~30개), 황토 덩이(드물게).
- 풀: 1 m 칸마다 풀 덮임 0~1(습기 잡음 × 생체량). 시각 프록시(REQUIREMENTS 5절 '풀의 세부')로 땅 색에만 쓴다.
- 같은 시드·청크 → 같은 자연물(청크마다 rng 씨앗 = (시드, 91, i, j)). 한 번 채운 청크는 다시 채우지 않는다(떠나면 얼리고 돌아오면 되살린다).
shortcut: 원점 청크 야영지(반경 15 m)에는 두지 않는다. 나무는 베거나 쓰러뜨릴 수 없다(움직이지 않는 몸체). 수관은 단단한 덩이다(던진 돌이 튄다).
나무 수·풀은 그 뒤 자라거나 줄지 않는다(집계 생체량과 따로). 강·호수는 여기서 만들지 않는다.
- 동물 개체 수 회복(A139, `renew`, 한 시간마다): 상세·곁 창 청크마다 종별 N = 산 마릿수 + 쌓인 몫 f가 로지스틱 dN/dt = r · max(N, 1) · (1 − N/K)로 는다
  (K = 처음 놓은 마릿수, max(N, 1)은 둘레에서 들어오는 몫). 산 마릿수가 round(N)보다 적으면 다 자란 한 마리가 그 청크 안, 산 사람에게서 SPAWN_AWAY 밖에 나타난다
  (질량은 바깥 계정). 창 밖에 있던 동안의 몫은 다시 열릴 때 한 번에 는다(마지막으로 센 틱부터).
shortcut: 짝짓기·새끼·자람이 없다(다 자란 개체가 나타난다). 집계 초식 동물(A80)과 따로 센다."""
import numpy as np
from .terrain import CAMP_R

TREES_MAX = 120
SAPLINGS = 0.25         # 어린나무 몫(지름 3~8 cm, 높이 1.2~2.5 m: 사람이 휘어 꺾거나 돌날로 자를 수 있다)
G_TREE = 7000           # 나무 묶음 번호(줄기·수관이 서로 부딪치지 않게)
TREELINE = 350.0        # m: 이 높이 위로 나무가 드물어진다(산맥, A98)
A_MIN = 30              # 물길이 되는 집수(위쪽 청크 수)
Q_UNIT = 0.17           # kg/s: 청크 하나의 평균 유출(한 해 비 약 1,000 mm의 1/3, 128 m 청크)
GRASS = (0.33, 0.45, 0.20)
SIZE = 128.0
GROWTH = dict(hare=0.34, deer=0.47)    # r /년: 사슴은 George Reserve가 불어나던 6년 해마다 약 60%(ln 1.6), 산토끼는 스코틀랜드 모형 λ 1.40(ln 1.4, 최댓값보다 낮을 수 있다)
SPAWN_AWAY = 30.0                      # m: 산 사람에게서 이보다 먼 곳에 나타난다
YEAR = 365.25 * 86400 / 0.002          # 틱


def field(seed, k, X, Y, L):
    """[0, 1] 매끈한 잡음(사인 겹, 규모 L m). 세계 좌표 함수라 청크 경계에서 잇는다."""
    rng = np.random.default_rng([seed, 97, k]); f = np.zeros_like(np.asarray(X, float))
    for s in (1.0, 0.43, 0.19):
        a, b = rng.uniform(0.7, 1.3, 2); p = rng.uniform(0, 2 * np.pi, 3)
        f = f + s * (np.sin(X / (L * s * a) + p[0]) * np.cos(Y / (L * s * b) + p[1]) + 0.5 * np.sin((X - Y) / (L * s) + p[2]))
    return np.clip(0.5 + f / 3.0, 0.0, 1.0)


from functools import lru_cache


@lru_cache(maxsize=4)
def drainage(seed, relief=True):
    """8 km 큰 규모 높이, 흐름 방향(평탄 번호, −1 웅덩이, −2 세계 밖), 집수(위쪽 청크 수, 자기 포함)."""
    from .chunks import elevation, down, N
    z = elevation(seed, relief); t = down(z).ravel(); acc = np.ones(N * N)
    for k in np.argsort(-z.ravel(), kind='stable'):
        if t[k] >= 0: acc[t[k]] += acc[k]
    return z, t, acc


def lake_chunks(seed, relief=True):
    """호수가 되는 웅덩이 청크 (i, j)(흐름의 끝, 집수 ≥ 3)."""
    from .chunks import N, HALF as CH
    _, t, acc = drainage(seed, relief); return [(int(k % N) - CH, int(k // N) - CH) for k in np.nonzero((t == -1) & (acc >= 3))[0]]


def stream_segments(seed, relief=True):
    """8 km 큰 규모 높이의 흐름 방향(청크 8방향 가장 가파른 아래)으로 집수를 세어, 집수 ≥ A_MIN인 청크에서 아래 청크 가운데까지 꺾은선 물길.
    폭 hw = 1 + 0.2 √집수 m(반폭: 집수 400이면 강폭 약 10 m), 깊이 D = 0.4 + 0.04 √집수 m, 굽이(양 끝 0, 진폭 ≤ 10 m). 같은 시드 → 같은 물길."""
    from .chunks import N, HALF as CH
    from .terrain import coarse
    z, t, acc = drainage(seed, relief)
    rng = np.random.default_rng([seed, 93]); out = []
    for k in np.nonzero((acc >= A_MIN) & (t >= 0))[0]:
        j, i = divmod(int(k), N); jt, it = divmod(int(t[k]), N)
        p0 = np.array([(i - CH) * SIZE, (j - CH) * SIZE]); p1 = np.array([(it - CH) * SIZE, (jt - CH) * SIZE])
        d = p1 - p0; L = np.linalg.norm(d); nrm = np.array([-d[1], d[0]]) / L; amp = min(10.0, 0.08 * L) * rng.uniform(0.5, 1.0); ph = rng.uniform(0, 2 * np.pi)
        u = np.linspace(0, 1, 33); P = p0 + u[:, None] * d + nrm * (amp * np.sin(np.pi * u) * np.sin(2 * np.pi * u + ph))[:, None]
        z0, z1 = coarse(seed, np.array([p0[0]]), np.array([p0[1]]), relief)[0], coarse(seed, np.array([p1[0]]), np.array([p1[1]]), relief)[0]
        out.append(dict(P=P, z0=float(z0), z1=float(min(z1, z0)), hw=1.0 + 0.2 * np.sqrt(acc[k]), D=0.4 + 0.04 * np.sqrt(acc[k]), acc=float(acc[k]), src=int(k), dst=int(t[k])))
    return out


def axis_at(t, z):
    """기운 줄기 t의 높이 z(세계)에서 축 점(x, y)."""
    return t['base'][:2] + t['lean'] * (z - t['base'][2]) / t['Ht']


def clash(p, t, m):
    """세계 점 p가 나무 t의 줄기나 수관(타원체)에서 m 안인가."""
    if t['base'][2] <= p[2] <= t['base'][2] + t['Ht'] and np.hypot(*(p[:2] - axis_at(t, p[2]))) < t['r'] + m: return True
    d = p - t['c']; return (np.hypot(d[0], d[1]) / (t['Rc'] + m)) ** 2 + (d[2] / (t['hc'] + m)) ** 2 < 1.0


def fit_crown(t, placed, m=0.1, r_min=0.15):
    """새 나무 t의 수관 반지름을 이웃 수관·줄기에 겹치지 않게 줄인다(A101: 수관은 속이 찬 몸체라 겹치면 깨어날 때 서로 민다).
    새 줄기가 이웃 수관을 뚫거나 반지름이 r_min보다 작아야 하면 None."""
    Rc = t['Rc']; c = t['c']; z0, z1 = c[2] - t['hc'], c[2] + t['hc']
    for o in placed:
        if abs(c[2] - o['c'][2]) < t['hc'] + o['hc']: Rc = min(Rc, np.hypot(*(c[:2] - o['c'][:2])) - o['Rc'] - m)
        if z0 < o['base'][2] + o['Ht'] and z1 > o['base'][2]: Rc = min(Rc, min(np.hypot(*(c[:2] - axis_at(o, z))) for z in (z0, c[2], z1)) - o['r'] - m)
        if t['base'][2] + t['Ht'] > o['c'][2] - o['hc'] and np.hypot(*(axis_at(t, o['c'][2]) - o['c'][:2])) < o['Rc'] + t['r'] + m: return None
    return Rc if Rc >= r_min else None


class Nature:
    def __init__(self, world):
        self.w = world; self.enabled = False; self.done = set(); self.counts = {}; self.roots = {}; self.log = []; self.detached = {}; self.herd = {}   # herd: (청크, 종) → dict(f 쌓인 몫, t 마지막 틱)

    def enable(self):
        c = self.w.chunks; self.enabled = True; self.populate(self.w.detail_chunk, float(c.B[c.home]), float(c.Hb[c.home]))

    def grass(self, xs, ys):
        """풀 덮임 0~1(세계 좌표 배열): 습기 잡음."""
        return field(self.w.seed, 3, xs, ys, 60.0)

    def populate(self, chunk, B=0.3, Hb=0.002):
        """청크 (i, j)에 자연물을 둔다(처음 한 번). B: 그 청크 집계 생체량(kg/m²), Hb: 집계 초식 동물(kg/m²)."""
        chunk = (int(chunk[0]), int(chunk[1]))
        if not self.enabled or chunk in self.done: return
        self.done.add(chunk); w = self.w; seed = w.seed
        rng = np.random.default_rng([seed, 91, chunk[0] + 10000, chunk[1] + 10000])
        org = np.array([SIZE * chunk[0], SIZE * chunk[1]]); n = dict(tree=0, stick=0, resin=0, stone=0, boulder=0, flint=0, ochre=0, bark=0, grass=0, seed=0, clay=0, hare=0, deer=0, lake=0)
        zc = float(w.ground(*org))
        segs = [s for s in (w.streams or []) if np.abs(s['P'] - org).max(1).min() < 80]
        def free(x, y):
            if chunk == (0, 0) and np.hypot(x, y) < CAMP_R + 3.0 or not (abs(x - org[0]) < 62 and abs(y - org[1]) < 62): return False
            return all(np.hypot(*(s['P'] - [x, y]).T).min() > s['hw'] + 2.0 + 10.0 / 32 for s in segs)   # 물길 둑 밖(꺾은선 표본 간격 여유)
        def wet(x, y):
            s = w.water.surf if w.in_window((x, y)) else None
            if s is None: return False
            j, i = s.ij(x, y); return s.h[j, i] > 1e-3
        # 나무
        P = org + rng.uniform(-62, 62, (TREES_MAX * 3, 2)); forest = field(seed, 1, P[:, 0], P[:, 1], 180.0)
        dens = np.clip(B / 0.3, 0.0, 2.0) * forest ** 2; keep = rng.uniform(0, 1, len(P)) < dens * (TREES_MAX / len(P)) * 3
        trees = []; trunks = []
        for (x, y), ok in zip(P, keep):
            if not ok or not free(x, y) or wet(x, y) or any(np.hypot(x - a, y - b) < 2.0 for a, b, _ in trees): continue
            if len(trees) >= TREES_MAX: break
            g = w.ground(x, y)
            if rng.uniform() > np.clip((TREELINE - g) / 150.0, 0.0, 1.0): continue              # 높은 곳은 나무가 드물다(나무 한계선)
            t_new = self.tree(x, y, rng, rng.uniform() < SAPLINGS, trunks)
            if t_new is None: continue                                                     # 줄기가 이웃 수관을 뚫는다
            trees.append((x, y, t_new['r'])); n['tree'] += 1; trunks.append(t_new)
        n['branch'] = self.branches(trunks, np.random.default_rng([seed, 92, chunk[0] + 10000, chunk[1] + 10000]))
        def lay(mat, kind, size, x, y, h):
            """땅에 놓인 채 잠든 물체(바닥이 땅 높이 + 2 mm)."""
            yaw = rng.uniform(0, 2 * np.pi); q = [np.cos(yaw / 2), 0, 0, np.sin(yaw / 2)]
            return w.add_object(mat, kind, size, [x, y, w.ground(x, y) + h + 0.002], q=q, active=False)
        def clear(x, y, d=0.3):
            return free(x, y) and not wet(x, y) and all(np.hypot(x - a, y - b) > rr + d for a, b, rr in trees)
        for a, b, rr in trees:
            for _ in range(rng.integers(0, 3)):
                t = rng.uniform(0, 2 * np.pi); d = rr + rng.uniform(0.6, 2.5); x, y = a + d * np.cos(t), b + d * np.sin(t)
                L, rad = rng.uniform(0.25, 0.75), rng.uniform(0.012, 0.035)
                if clear(x, y, 0.8): lay('wood', 'box', [L, rad, rad], x, y, rad); n['stick'] += 1
            if rng.uniform() < 0.15:
                t = rng.uniform(0, 2 * np.pi); x, y = a + (rr + 0.08) * np.cos(t), b + (rr + 0.08) * np.sin(t); s = rng.uniform(0.008, 0.015)
                if free(x, y) and not wet(x, y): lay('resin', 'box', [s, s * 0.8, s * 0.5], x, y, s * 0.5); n['resin'] += 1
            if rng.uniform() < 0.2:                                                          # 벗겨진 껍질(끈 재료)
                t = rng.uniform(0, 2 * np.pi); d = rr + rng.uniform(0.3, 1.0); x, y = a + d * np.cos(t), b + d * np.sin(t)
                if clear(x, y, 0.2): lay('bark', 'box', [rng.uniform(0.08, 0.18), 0.025, 0.003], x, y, 0.003); n['bark'] += 1
        rocky = min(1.0, float(field(seed, 2, org[0], org[1], 400.0)) + max(0.0, zc) / 300.0)
        for _ in range(int(150 + 250 * rocky)):
            x, y = org + rng.uniform(-62, 62, 2)
            if not clear(x, y): continue
            s = rng.uniform(0.01, 0.075) ** 1.0; mat = ('granite', 'basalt', 'sandstone')[int(rng.integers(0, 3))]
            pts = rng.normal(0, s, (16, 3)) * [1, rng.uniform(0.6, 1), rng.uniform(0.4, 0.8)]
            lay(mat, 'hull', pts, x, y, -pts[:, 2].min()); n['stone'] += 1
        for _ in range(int(rng.integers(5, 16))):
            x, y = org + rng.uniform(-60, 60, 2)
            if not clear(x, y, 1.0): continue
            s = rng.uniform(0.2, 0.6); pts = rng.normal(0, s, (20, 3)) * [1, rng.uniform(0.6, 1), rng.uniform(0.4, 0.7)]
            lay('granite', 'hull', pts, x, y, -pts[:, 2].min()); n['boulder'] += 1                # 무겁고 잠든 바위(깨고 굴릴 수 있다)
        if field(seed, 4, org[0], org[1], 300.0) > 0.6:
            for _ in range(int(rng.integers(10, 31))):
                x, y = org + rng.uniform(-62, 62, 2)
                if not clear(x, y): continue
                s = rng.uniform(0.015, 0.04); pts = rng.normal(0, s, (16, 3)) * [1, 0.8, 0.6]
                lay('flint', 'hull', pts, x, y, -pts[:, 2].min()); n['flint'] += 1
        if rng.uniform() < 0.3:
            for _ in range(int(rng.integers(1, 5))):
                x, y = org + rng.uniform(-62, 62, 2)
                if not clear(x, y): continue
                s = rng.uniform(0.015, 0.03); pts = rng.normal(0, s, (16, 3)) * [1, 0.8, 0.6]
                lay('ochre', 'hull', pts, x, y, -pts[:, 2].min()); n['ochre'] += 1
        for _ in range(int(rng.integers(10, 26))):                                          # 마른 풀 다발(불쏘시개·꼰 끈)
            x, y = org + rng.uniform(-62, 62, 2)
            if clear(x, y) and self.grass(np.array([x]), np.array([y]))[0] > 0.5: lay('grass', 'box', [rng.uniform(0.08, 0.15), 0.025, 0.02], x, y, 0.02); n['grass'] += 1
        from ..g_ecology.plants import seed_points
        from ..m_matter import materials
        sh = materials.get('seed')['plant']['seed_half']
        for _ in range(int(rng.integers(8, 21)) if zc < TREELINE else 0):                    # 야생 콩 씨앗: 봄에 싹 터 자라 여문다(G02)
            x, y = org + rng.uniform(-62, 62, 2)
            if clear(x, y) and self.grass(np.array([x]), np.array([y]))[0] > 0.4:
                w.add_object('seed', 'hull', seed_points(sh), [x, y, w.ground(x, y) + sh[2] + 0.002], active=False); n['seed'] += 1
        for s in segs:                                                                      # 강가 점토
            for k in rng.choice(len(s['P']), size=min(3, len(s['P'])), replace=False):
                p = s['P'][k]; q = s['P'][min(k + 1, len(s['P']) - 1)] - s['P'][max(k - 1, 0)]; nn = np.array([-q[1], q[0]]) / (np.linalg.norm(q) + 1e-9)
                x, y = p + nn * (s['hw'] + 1.5) * rng.choice([-1, 1])
                if abs(x - org[0]) < 60 and abs(y - org[1]) < 60 and not (chunk == (0, 0) and np.hypot(x, y) < CAMP_R + 3):
                    w.clay.add([x, y, w.ground(x, y) + 0.0005], R=0.04, H=0.05); n['clay'] += 1
        kg = Hb * SIZE * SIZE; rng = np.random.default_rng([seed, 93, chunk[0] + 10000, chunk[1] + 10000])   # 집계 초식 동물을 개체로(토끼 2.3 kg, 사슴 약 80 kg). 동물은 제 난수 줄(나무가 바뀌어도 그대로)
        for sp, share, m1, cap, key in (('hare_wild', 0.2, 2.3, 8, 'hare'), ('deer', 0.8, 80.0, 3, 'deer')):
            if zc > TREELINE + 100: continue
            r_home = 2 * (12.0 if sp == 'hare_wild' else 25.0)
            for _ in range(min(cap, int(kg * share / m1 + rng.uniform()))):
                for _try in range(20):
                    x, y = org + rng.uniform(-(62 - r_home), 62 - r_home, 2)
                    if clear(x, y, 1.0): w.animals.add(sp, [x, y, w.ground(x, y)], yaw=rng.uniform(0, 2 * np.pi)); n[key] += 1; break
        wat = w.water if chunk == tuple(w.detail_chunk) else next((w.dormant[sd['home']]['water'] for c, sd in w.side.items() if tuple(c) == chunk), None)
        if wat is not None: self._springs(chunk, org, segs, wat); n['lake'] = self._lake(chunk, org, wat)   # 첫 창과 곁 창(A101) 모두. 보관 청크(창 밖)는 집계 물

        self.counts[chunk] = n

    def _lake(self, chunk, org, wat):
        """웅덩이 청크(큰 규모 흐름의 끝, 집수 ≥ 3)면 가운데에서 이어진 낮은 칸을 수면 = 가운데 땅 + 최대 min(2.5, 0.8 + 0.08 √집수) m까지 채운다
        (창 가장자리에 닿으면 수면을 낮춘다). wat: 그 청크 창의 물. 채운 kg."""
        from scipy import ndimage
        from .chunks import N, HALF as CH
        w = self.w; _, t, acc = drainage(w.seed, True); me = (chunk[1] + CH) * N + (chunk[0] + CH)
        if t[me] != -1 or acc[me] < 3: return 0.0
        s = wat.surf; g0 = w.ground(*org); j, i = s.ij(org[0], org[1])
        for level in g0 + np.linspace(min(2.5, 0.8 + 0.08 * np.sqrt(acc[me])), 0.2, 12):   # 창 가장자리에 닿지 않는 가장 높은 수면(열린 경계로 빠지지 않게)
            lab, _ = ndimage.label(s.z < level); m = (lab == lab[j, i]) & (lab[j, i] > 0)
            if m.any() and not (m[0].any() or m[-1].any() or m[:, 0].any() or m[:, -1].any()):
                before = s.mass(); wat.fill(level, mask=m); return s.mass() - before
        return 0.0

    def _springs(self, chunk, org, segs, wat):
        """물길 샘(wat: 그 청크 창의 물): 위 청크에서 들어오는 물길은 창 안으로 들어서는 첫 점에 그 집수 × Q_UNIT, 이 청크에서 시작하는 물길은 가운데에
        (이 청크 집수 − 들어오는 물길 집수) × Q_UNIT(작은 지류와 이 청크 몫)."""
        from .chunks import N, HALF as CH
        w = self.w; me = (chunk[1] + CH) * N + (chunk[0] + CH); inflow = 0.0
        for s in segs:
            if s['dst'] == me:
                inside = np.nonzero(np.abs(s['P'] - org).max(1) < 62.0)[0]
                if len(inside): x, y = s['P'][inside[0]]; wat.add_spring(x, y, s['acc'] * Q_UNIT); inflow += s['acc']
        out = [s for s in segs if s['src'] == me]
        if out:
            q = (out[0]['acc'] - inflow) * Q_UNIT
            if q > 0: wat.add_spring(org[0], org[1], q)
        self.springs = getattr(self, 'springs', 0) + 1

    def terrain_bins(self, tris, soil, levels=5):
        """지형 삼각형을 풀 덮임(시각 프록시)으로 색 단계에 나눈다: [(삼각형, 색)]."""
        T = np.asarray(tris, np.float32).reshape(-1, 9); c = (T[:, 0:2] + T[:, 3:5] + T[:, 6:8]) / 3
        g = np.floor(self.grass(c[:, 0].astype(float), c[:, 1].astype(float)) * (levels - 1) + 0.5) / (levels - 1)
        out = []
        for v in np.unique(g):
            rgb = tuple(np.round(np.asarray(soil) * (1 - 0.8 * v) + np.array(GRASS) * 0.8 * v, 3)); out.append((T[g == v], rgb))
        return out

    # ---- 뿌리(A100): 줄기는 움직이는 나무 몸체이고 뿌리 자리에서 땅과 고정 이음으로 묶인다 ----
    def tree(self, x, y, rng, sap, trunks):
        """(x, y)에 나무 하나(줄기·수관, 뿌리로 땅에 묶음)를 세운다. sap: 어린 나무. 줄기가 trunks의 수관을 뚫으면 None(아무것도 만들지 않는다)."""
        w = self.w
        r, Ht = (rng.uniform(0.015, 0.04), rng.uniform(1.2, 2.5)) if sap else (rng.uniform(0.08, 0.22), rng.uniform(3.0, 8.0))
        ang = np.linspace(0, 2 * np.pi, 9)[:8]; ring = np.stack([r * np.cos(ang), r * np.sin(ang)], 1)
        gb = max(w.ground(x + a_, y + b_) for a_, b_ in ring) + 0.002                  # 밑면이 땅에 박히지 않게(뿌리 이음이 땅 접촉과 다투지 않게)
        lean = np.tan(np.radians(rng.uniform(1.0, 4.0))) * Ht * np.array([np.cos(t_ := rng.uniform(0, 2 * np.pi)), np.sin(t_)])   # 나무는 조금 기운다(잘리면 그쪽으로 쓰러진다)
        Rc, hc = (rng.uniform(0.3, 0.6), rng.uniform(0.3, 0.6)) if sap else (rng.uniform(1.0, 2.5) * Ht / 6.0, rng.uniform(1.5, 3.0) * Ht / 6.0)
        u = rng.normal(size=(24, 3)); u /= np.linalg.norm(u, axis=1, keepdims=True)
        t_new = dict(base=np.array([x, y, gb]), lean=lean, Ht=Ht, r=r, c=np.array([x + lean[0], y + lean[1], gb + Ht]), Rc=Rc, hc=hc)
        Rc = fit_crown(t_new, trunks)
        if Rc is None: return None
        V = np.concatenate([np.c_[ring, np.zeros(8)], np.c_[ring * 0.7 + lean, np.full(8, Ht)]])
        tr = w.add_object('wood', 'hull', V, [x, y, gb], grain=[0, 0, 1], active=False)
        t_new['Rc'] = Rc; C = u * [Rc, Rc, hc]
        cr = w.add_object('foliage', 'hull', C, t_new['c'], active=False)          # 줄기 끝이 수관 가운데
        self.root(tr, cr, np.array([x, y, gb]), r)
        return dict(t_new, tr=tr, sap=sap)

    def root(self, tr, cr, base, r):
        """줄기 tr(밑 가운데 base)을 땅에, 수관 cr을 줄기 끝에 묶는다. 뿌리 상한: 당김 = 나무 인장 강도 대신 휨 강도 × 단면(뽑히기),
        토크 = 휨 강도 × 단면 계수 π r³ / 4(꺾이기). 수관 이음은 수관 무게의 50배·토크 같은 값(바람·사람이 흔들어도 그대로, 줄기와 함께 쓰러진다)."""
        from ..m_matter import materials
        w = self.w; fb = materials.get('wood')['bend_strength']
        self.n_grp = getattr(self, 'n_grp', 0) + 1; g = G_TREE + self.n_grp
        for o in (tr, cr): w.core.set_bind(w.objects[o]['body'], g)
        R, x = w.body_frame(tr); m_c = w.ledger[('object', cr)]
        rec = dict(crown=cr, base_local=R.T @ (np.asarray(base, float) - x), top_local=R.T @ (w.body_frame(cr)[1] - x),
                   F=float(fb * np.pi * r * r), T=float(fb * np.pi * r ** 3 / 4), Fc=float(50 * m_c * 9.81), g=g, con=None, ccon=None)
        self.roots[tr] = rec; self._bind(tr)

    def branches(self, trunks, rng):
        """큰 나무마다 손이 닿는 높이(1.3~2.3 m)에 산 가지 0~3개(A101). 가지는 줄기에 고정 이음으로 붙은 나무 몸체이고
        이음 상한은 뿌리와 같은 꼴(휨 강도 × 가지 단면·단면 계수): 매달리거나 세게 당기면 꺾여 떨어진 막대가 된다."""
        w = self.w; k = 0
        for t in trunks:
            if t.get('sap'): continue
            tr, base, lean, Ht, r = t['tr'], t['base'], t['lean'], t['Ht'], t['r']
            near = [o for o in trunks if o['tr'] != tr and np.hypot(*(o['c'][:2] - base[:2])) < o['Rc'] + 2.0]   # 가지 끝은 축에서 1.2 m 안
            for _ in range(rng.integers(0, 4)):
                h = rng.uniform(1.3, min(2.3, Ht - 0.8)); ph = rng.uniform(0, 2 * np.pi); th = np.radians(rng.uniform(15, 40))
                L = rng.uniform(0.5, 0.9); rh = r * (1 - 0.3 * h / Ht); rb = min(0.4 * rh, rng.uniform(0.012, 0.03))
                axis = base + np.array([*(lean * h / Ht), h]); d = np.array([np.cos(ph) * np.cos(th), np.sin(ph) * np.cos(th), np.sin(th)])
                if any(clash(axis + d * (rh + L * f), o, 0.1) for o in near for f in (0.25, 0.5, 0.75, 1.0)): continue   # 이웃 나무(줄기·수관)에 닿지 않게
                e1 = np.cross(d, [0, 0, 1.0]); e1 /= np.linalg.norm(e1); e2 = np.cross(d, e1)
                ang = np.linspace(0, 2 * np.pi, 7)[:6]; ring = np.cos(ang)[:, None] * e1 + np.sin(ang)[:, None] * e2
                V = np.concatenate([ring * rb, ring * rb * 0.5 + d * (L + 0.5 * rh)])        # 밑은 줄기 속 반지름 절반 깊이부터
                br = w.add_object('wood', 'hull', V, axis + d * 0.5 * rh, grain=d, active=False)
                self.attach(tr, br, axis + d * rh, rb); k += 1
        return k

    def attach(self, tr, br, p, rb):
        """가지 br을 줄기 tr의 점 p(세계)에 묶는다(상한: 휨 강도 × π rb², × π rb³/4)."""
        from ..m_matter import materials
        w = self.w; fb = materials.get('wood')['bend_strength']; rec = self.roots[tr]
        w.core.set_bind(w.objects[br]['body'], rec['g']); R, x = w.body_frame(tr)
        rec.setdefault('parts', []).append(dict(obj=br, local=R.T @ (np.asarray(p, float) - x), F=float(fb * np.pi * rb * rb), T=float(fb * np.pi * rb ** 3 / 4), con=None))
        self._bind(tr)

    def _bind(self, tr):
        """tr의 풀린 이음(뿌리·수관·가지)을 묶는다. 이미 묶인 것은 그대로."""
        w = self.w; rec = self.roots[tr]; R, x = w.body_frame(tr); tb = w.objects[tr]['body']
        self.n_con = getattr(self, 'n_con', 0)
        if rec['con'] is None and rec['base_local'] is not None:
            self.n_con += 1; rec['con'] = w.core.bind(tb, self._terrain_at(x), R @ rec['base_local'] + x, rec['F'], rec['T'], G_TREE + 100000 + self.n_con)
        cr = rec['crown']
        if rec['ccon'] is None and cr is not None and w.objects[cr]['body'] is not None:
            self.n_con += 1; rec['ccon'] = w.core.bind(tb, w.objects[cr]['body'], R @ rec['top_local'] + x, rec['Fc'], rec['Fc'] * 2.0, G_TREE + 100000 + self.n_con)
        rec['parts'] = [p for p in rec.get('parts', []) if p['obj'] in w.objects]   # 지워진 가지(탔다)는 뺀다
        for p in rec['parts']:
            if p['con'] is None and w.objects[p['obj']]['body'] is not None:
                self.n_con += 1; p['con'] = w.core.bind(tb, w.objects[p['obj']]['body'], R @ p['local'] + x, p['F'], p['T'], G_TREE + 100000 + self.n_con)

    def _terrain_at(self, x):
        w = self.w
        if w.in_window(x): return w.terrain_body
        for sd in w.side.values():
            if w.in_window(x, sd['origin']): return sd['body']
        return w.terrain_body

    def release(self, o):
        """o(줄기·수관)를 지우거나 얼리기 전에 이음을 푼다(구속이 지운 몸체를 가리키지 않게). 기록은 남긴다(되살리면 다시 묶는다)."""
        w = self.w
        for tr, rec in self.roots.items():
            parts = rec.get('parts', [])
            if o in (tr, rec['crown']):
                for k in ('con', 'ccon'):
                    if rec[k] is not None: w.core.remove_constraint(rec[k]); rec[k] = None
                for p in parts:
                    if p['con'] is not None: w.core.remove_constraint(p['con']); p['con'] = None
                rec['loose'] = True
            for p in parts:
                if p['obj'] == o and p['con'] is not None: w.core.remove_constraint(p['con']); p['con'] = None; rec['loose'] = True

    def reattach(self):
        """되살린 나무(얼렸던 것)를 다시 묶는다. 묶인 상대 몸체가 지워져 죽은 이음(창을 옮기며 지운 지형, A157)도 지금 몸체로 다시 묶는다."""
        w = self.w
        for tr, rec in self.roots.items():
            if rec.get('loose') or w.objects[tr]['body'] is None: continue
            dead = [k for k in ('con', 'ccon') if rec[k] is not None and not w.core.constraint_alive(rec[k])]
            for k in dead: rec[k] = None
            for p in rec.get('parts', []):
                if p['con'] is not None and not w.core.constraint_alive(p['con']): p['con'] = None; dead.append(p)
            if dead: self._bind(tr)
        for tr, rec in self.roots.items():
            if rec.get('loose') and w.objects[tr]['body'] is not None and (rec['crown'] is None or w.objects[rec['crown']]['body'] is not None):
                rec['loose'] = False
                for o in [tr, rec['crown'], *(p['obj'] for p in rec.get('parts', []))]:   # 녹인 몸체는 묶음(서로 부딪치지 않음)이 없다
                    if o is not None and o in w.objects and w.objects[o]['body'] is not None: w.core.set_bind(w.objects[o]['body'], rec['g'])
                self._bind(tr)

    def on_split(self, obj, k):
        """줄기가 잘렸다(S04): 뿌리는 그 자리(뿌리 점)에 더 가까운 조각이, 수관은 수관 이음 점에 더 가까운 조각이 갖는다.
        잘린 윗부분은 뿌리 없이 쓰러지고 수관은 그 윗부분과 함께 간다."""
        w = self.w; rec = self.roots.get(obj)
        if rec is None: return
        for key in ('con', 'ccon'):
            if rec[key] is not None: w.core.remove_constraint(rec[key]); rec[key] = None
        for p in rec.get('parts', []):
            if p['con'] is not None: w.core.remove_constraint(p['con']); p['con'] = None
        Ro, xo = w.body_frame(obj)
        def near(p):                                                       # 세계 점 p에 더 가까운 조각
            da = np.min(np.linalg.norm(w.mesh_world(obj)[0] - p, axis=1)); db = np.min(np.linalg.norm(w.mesh_world(k)[0] - p, axis=1))
            return obj if da <= db else k
        base_w = Ro @ rec['base_local'] + xo if rec['base_local'] is not None else None
        top_w = Ro @ rec['top_local'] + xo
        self.roots.pop(obj)
        holders = {}
        if base_w is not None: holders.setdefault(near(base_w), {})['base'] = base_w
        if rec['crown'] is not None: holders.setdefault(near(top_w), {})['top'] = top_w
        for p in rec.get('parts', []):                                     # 가지는 붙은 점에 더 가까운 조각이 갖는다
            pw = Ro @ p['local'] + xo; holders.setdefault(near(pw), {}).setdefault('parts', []).append((p, pw))
        for piece, h in holders.items():
            Rp, xp = w.body_frame(piece)
            self.roots[piece] = dict(rec, base_local=Rp.T @ (h['base'] - xp) if 'base' in h else None,
                                     top_local=Rp.T @ (h['top'] - xp) if 'top' in h else rec['top_local'],
                                     crown=rec['crown'] if 'top' in h else None, con=None, ccon=None,
                                     parts=[dict(p, local=Rp.T @ (pw - xp), con=None) for p, pw in h.get('parts', [])])
            self._bind(piece)
        self.log.append((w.clock.tick, 'cut', obj, k))

    def watch(self):
        """코어가 놓은 뿌리 이음(꺾이거나 뽑힘)을 거둔다."""
        w = self.w
        for tr, rec in list(self.roots.items()):
            if rec['con'] is not None and not w.core.constraint_alive(rec['con']):
                rec['con'] = None; rec['base_local'] = None; self.log.append((w.clock.tick, 'uprooted', tr))
            for p in [p for p in rec.get('parts', []) if p['con'] is not None and not w.core.constraint_alive(p['con'])]:
                rec['parts'].remove(p); self.detached[p['obj']] = tr                    # 꺾여 떨어진 가지: 이제 막대다. 줄기 속에 박혔던 밑이 빠져나간 뒤 줄기와도 부딪친다
                self.log.append((w.clock.tick, 'branch_off', tr, p['obj']))
        for o, tr in list(self.detached.items()):
            if o not in w.objects or w.objects[o]['body'] is None or tr not in w.objects or w.objects[tr]['body'] is None: self.detached.pop(o); continue
            Vt = w.mesh_world(tr)[0]; F = w.geom.get(tr)['F']; nf = np.cross(Vt[F[:, 1]] - Vt[F[:, 0]], Vt[F[:, 2]] - Vt[F[:, 0]])
            nf /= np.linalg.norm(nf, axis=1, keepdims=True) + 1e-300; d = w.mesh_world(o)[0][:, None, :]
            if not ((np.einsum('pfk,fk->pf', d - Vt[F[:, 0]][None], nf) < 0.01).all(1)).any():   # 가지 꼭짓점이 하나도 줄기(1 cm 여유) 안에 없다
                w.core.set_bind(w.objects[o]['body'], 0); self.detached.pop(o)

    def renew(self, tick):
        """동물 개체 수 회복(A139): 상세·곁 창 청크의 종마다 로지스틱으로 N을 늘리고 모자란 마리를 놓는다."""
        if not self.enabled: return
        w = self.w; T = w.core.poses64(np.array([a['torso'] for a in w.agents], np.uint32))[:, :2] if w.agents else np.zeros((0, 2))
        for c in sorted({tuple(w.detail_chunk)} | {tuple(k) for k in w.side}):
            if c not in self.counts: continue
            org = SIZE * np.array(c, float)
            for sp, key in (('hare_wild', 'hare'), ('deer', 'deer')):
                K = self.counts[c][key]
                if not K: continue
                st = self.herd.setdefault((c, key), dict(f=0.0, t=int(tick)))
                n = sum(1 for o, a in w.animals.a.items() if a['alive'] and a['sp'] == sp and w.objects[o]['body'] is not None and (np.abs(a['home'] - org) < SIZE / 2).all())
                Ne = max(n + st['f'], 1.0); e = np.exp(-GROWTH[key] * (tick - st['t']) * w.rate / YEAR)   # 생활 시간(A140)
                st['f'] = min(st['f'] + max(0.0, K / (1 + (K / Ne - 1) * e) - Ne), K - n); st['t'] = int(tick)
                rng = np.random.default_rng([w.seed, 94, c[0] + 10000, c[1] + 10000, int(tick)]); r_home = 2 * (12.0 if key == 'hare' else 25.0)
                while st['f'] >= 0.5 and n < K:
                    p = next((p for p in org + rng.uniform(-(62 - r_home), 62 - r_home, (20, 2)) if self._open(p, T)), None)
                    if p is None: break                                                    # 빈자리가 없으면 다음 시간에
                    w.animals.add(sp, [p[0], p[1], w.ground(*p)], yaw=rng.uniform(0, 2 * np.pi), fund=('external', 'world')); st['f'] -= 1.0; n += 1
                    self.log.append((int(tick), 'renew', c, key))

    def _open(self, p, T):
        """동물이 나타날 빈자리: 상세 창 안, 물 밖, 산 사람에게서 SPAWN_AWAY 밖, 물체 겉(나무 포함)에서 1 m 밖."""
        w = self.w
        if not w.in_any_window(p) or (len(T) and np.min(np.linalg.norm(T - p, axis=1)) <= SPAWN_AWAY): return False
        if w.in_window(p):
            s = w.water.surf; j, i = s.ij(*p)
            if s.h[j, i] > 1e-3: return False
        objs = [o for o, d in w.objects.items() if d.get('body') is not None]
        X = w.core.poses64(np.array([w.objects[o]['body'] for o in objs], np.uint32))[:, :2]
        near = np.nonzero(np.linalg.norm(X - p, axis=1) < 15.0)[0]
        return not any(np.linalg.norm(X[i] - p) - w._reach(objs[i]) <= 1.0 for i in near)

    def state(self): return dict(enabled=self.enabled, done=sorted(self.done), counts=dict(self.counts), herd={k: dict(v) for k, v in self.herd.items()}, roots={k: dict(v, parts=[dict(p) for p in v.get('parts', [])]) for k, v in self.roots.items()},
                                 n_grp=getattr(self, 'n_grp', 0), n_con=getattr(self, 'n_con', 0), log=list(self.log), detached=dict(self.detached))
    def load(self, st):
        st = st or {}; self.enabled = st.get('enabled', False); self.done = {tuple(c) for c in st.get('done', [])}; self.counts = dict(st.get('counts', {})); self.herd = {k: dict(v) for k, v in st.get('herd', {}).items()}
        self.roots = {k: dict(v, parts=[dict(p) for p in v.get('parts', [])]) for k, v in st.get('roots', {}).items()}; self.n_grp = st.get('n_grp', 0); self.n_con = st.get('n_con', 0); self.log = list(st.get('log', [])); self.detached = dict(st.get('detached', {}))
