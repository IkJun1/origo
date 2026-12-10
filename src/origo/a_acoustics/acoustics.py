"""소리(A01·A02·A04, ARCHITECTURE 3.4절). 물리 프로세스 안에서 제어 틱마다 돈다(A49).
- 음원: 개체의 발성(B가 준 입 1 m 앞 음압 파형, 160샘플/10 ms)과 충돌(코어 충돌 사건). 사건 없는 소리는 없다.
- 충돌음(A01): PyImpact(TDW, BSD-2) 합성부를 고쳐 쓴다(ENGINE_MEASUREMENTS 10.1 3): 두 물체의 재료 모드 표(물성 impact_modes)와
  크기 등급에서 모드를 뽑아 감쇠 코사인을 더하고, 반 사인 접촉력(길이 = min(1 ms/kg × 질량, 2 ms))으로 감싼다. 고친 점: 진폭은 첫 충돌
  정규화가 아니라 충격량에 비례한다(1 m에서 P_REF × J / 1 N·s), 크기 등급 분기의 닿지 않는 가지를 없앴다, 각 물체의 모드는 그 물체의
  공명과 짝짓는다, 잡음 난수는 사건마다 (세계 시드, 시작 틱, 몸체 쌍)으로 정한다(충돌 순서·복원과 무관).
- 전파(A02): 귀마다 음속(공기 칸 온도로) 지연, 1/r 감쇠(기준 1 m), 가림. 가림은 음원 → 귀 광선(말하는/듣는 몸은 무시)이 막히면
  막은 물체 위로 돌아가는 경로 차 δ로 Maekawa 감쇠 10·log10(3 + 20N)(N = 2δf/c, 500 Hz에서)와 차단 주파수 c/(2δ)의 1차 저역 통과.
- 두 귀(A04): 귀 위치(눈 높이, 몸통 좌우 ±9 cm)마다 따로 지연·감쇠를 계산한다(두 귀 시간차는 기하에서).
- 출력: 개체마다 두 귀 160샘플(16 kHz)을 지연 줄(1초 고리)에서 읽는다. 충돌 사건은 10 ms 창이 끝나야 나오므로 출력은 20 ms 늦다(A50).
- 사람 사양(B BD2): 소리 프로세스가 32 kHz로 그리고(작업의 표본 번호는 16 kHz 기준 그대로, 세계는 사양과 무관), 머리 그림자를 건다:
  Brown·Duda 1998 구형 머리(반지름 8.75 cm)의 1극 1영점 필터 H(s) = (αs + β)/(s + β), β = 2c/a, α(θ) = 1.05 + 0.95 cos(θ/150° · 180°),
  θ = 귀 바깥 축과 머리 중심 → 음원 방향의 각(경로마다 세계가 계산한다). 발성(16 kHz 파형)은 선형 보간으로 올린다.
shortcut: 기본 사양에는 머리 그림자(두 귀 레벨 차)가 없다. 반사·잔향·공기 흡수가 없다. 가림 우회는 위쪽 한 경로만 본다. 긁힘 소리는 없다.
  32 kHz에서 발성은 8 kHz 위가 비어 있다(B 합성이 16 kHz)."""
import json, math, os
import numpy as np
from ..m_matter import materials
from ..i_interface import body_spec as bs
from ..o_optics.scene import quat_mat
from ..f_fluids.wading import MOUTH

FS, BLOCK, TICK_SAMPLES = 16000, 160, 32           # 2 ms 틱 = 32샘플, 제어 틱 = 160샘플
RING = 1 << 14
LAG = 2 * BLOCK                                     # 출력 지연 20 ms
P_REF = 2.0                                          # 충격량 1 N·s 충돌의 1 m 음압 최댓값(Pa, 어림·미검증)
P_MIN = 1e-3                                         # 이보다 작은 충돌음(가장 가까운 귀의 최댓값, 약 34 dB SPL)은 만들지 않는다(A51)
MAX_IMPACTS = 4                                      # 제어 틱(10 ms)마다 합성하는 충돌음 수 상한(큰 것부터, A51)
EAR_Y = bs.EAR_GAP / 2
HEAD_A = 0.0875                                      # 머리 그림자 구 반지름(m, Brown·Duda 1998)
DATA = os.path.join(os.path.dirname(__file__), 'pyimpact_data')
_cache = {}


def mode_data(name, size):
    key = (name, size)
    if key not in _cache:
        with open(os.path.join(DATA, f'{name}_{size}_mm.json')) as f: _cache[key] = json.load(f)
    return _cache[key]


def size_class(extent_sum):
    """PyImpact 크기 등급(원문의 닿지 않는 가지 s ≤ 0.02를 고쳐 순서대로)."""
    for i, s in enumerate((0.1, 0.25, 0.5, 1.0, 3.0)):
        if extent_sum <= s: return i
    return 5


def modes(data, rng):
    """재료 자료의 중심값에 정규 잡음을 더해 모드 10개(원문 _get_object_modes)."""
    cf = np.asarray(data['cf'], float); op = np.asarray(data['op'], float); rt = np.asarray(data['rt'], float)
    f = np.maximum(cf + rng.normal(0, cf / 10), 20.0); p = op + rng.normal(0, 10, len(op)); t = np.maximum(rt + rng.normal(0, rt / 10), 0.001)
    return f, p, t * 1e3                               # Hz, dB, ms


def sum_modes(f, p, t, resonance, fs=FS):
    """감쇠 코사인의 합(원문 Modes.sum_modes). 나이퀴스트를 넘는 모드는 뺀다."""
    out = np.zeros(1)
    for fi, pi, ti in zip(f, p, t):
        if fi >= 0.47 * fs: continue
        H = 80 + pi; L = ti * H / 60; n = max(1, int(math.ceil(L / 1e3 * fs)))
        tt = np.arange(n) / fs
        m = np.cos(2 * np.pi * fi * tt) * 10 ** (pi / 20) * 10 ** (-(tt * (60 / (ti * resonance / 1e3))) / 20)
        if len(m) > len(out): m[:len(out)] += out; out = m
        else: out[:len(m)] += m
    return out


def impact_wave(seed, mats, sizes, mass, J, start=None, fs=FS):
    """충돌음 파형(1 m 음압, Pa). mats: 두 물체의 모드 표 이름(없으면 None), sizes: 크기 등급, mass: 작은 쪽 질량."""
    rng = np.random.default_rng(seed); h = np.zeros(1)
    for name, sz in zip(mats, sizes):
        if name is None: continue
        f, p, t = modes(mode_data(name, sz), rng); m = sum_modes(f, p, t, 0.5, fs)
        if len(m) > len(h): m[:len(h)] += h; h = m
        else: h[:len(m)] += m
    if not np.any(h): return None
    tc = min(0.001 * mass, 2e-3); frc = np.sin(np.linspace(0, np.pi, max(2, int(np.ceil(tc * fs)))))
    x = np.convolve(h, frc); x = P_REF * J * x / np.abs(x).max()
    keep = np.nonzero(np.abs(x) > 1e-4 * np.abs(x).max())[0]
    return x[:keep[-1] + 1]                                       # 들리지 않는 꼬리는 자른다


class Renderer:
    """합성과 지연 줄(소리 프로세스 쪽, 상태를 바꾸지 않는 세계의 함수). 작업 하나 = 제어 틱 하나의 음원과 경로."""
    def __init__(self, n, fs=FS, shadow=False):
        self.fs, self.shadow, self.m = fs, shadow, fs // FS; self.ring = RING * self.m
        self.buf = np.zeros((n, 2, self.ring)); self.lp = {}; self.out = np.zeros((n, 2, BLOCK * self.m), np.float32)

    def _up(self, x):
        """16 kHz 파형 → fs(선형 보간)."""
        return x if self.m == 1 else np.interp(np.arange(len(x) * self.m) / self.m, np.arange(len(x)), x)

    def _shadow(self, x, ct, c, key):
        """머리 그림자(Brown·Duda 1998), 쌍선형 변환. ct = cos θ. 상태는 key마다 이어진다."""
        if not self.shadow: return x
        th = math.acos(float(np.clip(ct, -1, 1))); al = 1.05 + 0.95 * math.cos(th / (5 * math.pi / 6) * math.pi); be = 2 * c / HEAD_A; K = 2 * self.fs
        b = [(al * K + be) / (K + be), (be - al * K) / (K + be)]; a = [1.0, (be - K) / (K + be)]
        from scipy.signal import lfilter
        z = self.lp.get(('s', key)) if key is not None else None
        y, zf = lfilter(b, a, x, zi=z if z is not None else [0.0])
        if key is not None: self.lp[('s', key)] = zf
        return y

    def _filter(self, x, delta, c, key):
        """가림 감쇠: Maekawa(500 Hz) 넓은 띠 이득 + 차단 주파수 c/(2δ)의 1차 저역 통과(상태는 key마다 이어진다)."""
        if delta <= 0: self.lp.pop(key, None); return x
        g = 10 ** (-10 * np.log10(3 + 20 * 2 * delta * 500 / c) / 20)
        fc = float(np.clip(c / (2 * delta), 100.0, 7000.0)); a = math.exp(-2 * math.pi * fc / self.fs)
        from scipy.signal import lfilter
        y, _ = lfilter([1 - a], [1, -a], x, zi=[self.lp.get(key, 0.0) * a])
        if key is not None: self.lp[key] = float(y[-1])
        return g * y

    def _add(self, k, e, x, start, delay):
        """귀 (k, e) 지연 줄에 파형 x를 표본 시각 start + delay(초)에 선형 보간으로 더한다(연속 구간 덧셈, 고리 끝에서 나눈다)."""
        pos = start * self.m + delay * self.fs; i0 = int(math.floor(pos)); fr = pos - i0     # start: 16 kHz 표본 번호
        y = np.empty(len(x) + 1); y[:-1] = x * (1 - fr); y[-1] = 0.0; y[1:] += x * fr
        b = self.buf[k, e]; R = self.ring; j = i0 % R; n1 = min(len(y), R - j)
        b[j:j + n1] += y[:n1]
        if n1 < len(y): b[:len(y) - n1] += y[n1:]

    def render(self, job, emit=True):
        """작업을 지연 줄에 넣고(emit이면) 20 ms 늦은 블록을 out에 꺼낸다."""
        s0 = job['s0']
        for k, wave, paths in job['voices']:
            w = self._up(wave)
            for j, e, r, c, dl, ct in paths: self._add(j, e, self._shadow(self._filter(w / r, dl, c, ('v', k, j, e)), ct, c, ('v', k, j, e)), s0, r / c)
        for spec, paths in job['impacts']:
            x = impact_wave(*spec, fs=self.fs)
            if x is None: continue
            for j, e, r, c, dl, ct in paths: self._add(j, e, self._shadow(self._filter(x / r, dl, c, None), ct, c, None), spec[5], r / c)
        if emit:
            m = self.m; idx = np.arange((s0 - LAG) * m, (s0 - LAG + BLOCK) * m) % self.ring
            self.out = self.buf[:, :, idx].astype(np.float32); self.buf[:, :, idx] = 0.0
        return self.out


class Acoustics:
    """물리 프로세스 쪽: 음원과 경로(거리·음속·가림 경로 차)를 계산해 작업을 만든다(가림 광선은 제어 틱마다 한 번에).
    remote가 아니면 같은 프로세스의 Renderer로 바로 그린다(시험). 최근 1초 작업을 들고 있어 복원 뒤 지연 줄을 다시 만든다."""
    def __init__(self, world):
        self.w = world; self.renderer = None; self.out = None; self.log = []; self.jobs = []; self.remote = False; self.last_job = None; self.cache = {}

    def state(self): return dict(jobs=list(self.jobs))

    def load(self, s):
        self.jobs = list(s['jobs']); self.renderer = None
        if self.jobs:
            self.renderer = Renderer(len(self.w.agents))
            for j in self.jobs[:-1]: self.renderer.render(j, emit=True)
            self.out = self.renderer.render(self.jobs[-1])

    def _body_sound(self, bid):
        """몸체의 (모드 표 이름, 크기 등급, 질량). 물체·revision마다 캐시한다."""
        w = self.w; o = w.body_obj.get(bid)
        key = (bid, w.geom.get(o)['rev'] if o is not None else -1)
        v = self.cache.get(key)
        if v is None:
            m = w.body_material(bid); nm = m.get('impact_modes') if m else None
            if o is not None and 'V' in w.geom.get(o):
                V = w.geom.get(o)['V']; v = (nm, size_class(float(np.ptp(V, 0).sum())), w.ledger[('object', o)])
            else: v = (nm, 5, 1e9)
            if len(self.cache) > 20000: self.cache.clear()
            self.cache[key] = v
        return v

    def heads(self):
        """개체마다 입 위치(n, 3)와 두 귀 위치(n, 2, 3)(세계)."""
        w = self.w
        if getattr(self, '_tid', None) is None or len(self._tid) != len(w.agents): self._tid = np.array([a['torso'] for a in w.agents], np.uint32)
        X = w.core.poses64(self._tid); c = X[:, :3]
        y = np.asarray(w.gaze_yaw, float)[:len(X)] if len(w.gaze_yaw) == len(X) else np.zeros(len(X))
        Rz = np.zeros((len(X), 3, 3)); Rz[:, 0, 0] = Rz[:, 1, 1] = np.cos(y); Rz[:, 1, 0] = np.sin(y); Rz[:, 0, 1] = -np.sin(y); Rz[:, 2, 2] = 1
        R = quat_mat(X[:, 3:7]) @ Rz                                     # 귀·입은 고개를 따라 돈다(고개 좌우, A125·A144)
        z = bs.EYE_Z - bs.TORSO['z']
        ears = np.stack([c + R @ np.array([0, EAR_Y, z]), c + R @ np.array([0, -EAR_Y, z])], 1)
        mouth = c + R @ MOUTH                                           # 목소리는 먹는 입에서 난다(A133). 입도 고개를 따라 돈다(A144, wading.mouth_at)
        return mouth, ears

    def plan(self, tick_end, voices=None, impacts=()):
        w = self.w; n = len(w.agents); s0 = (tick_end - 5) * TICK_SAMPLES
        if (voices is None or not np.any(voices)) and not len(impacts):
            job = dict(s0=s0, tick=tick_end, voices=[], impacts=[]); self.jobs.append(job); self.jobs = self.jobs[-100:]; self.last_job = job
            return job
        mouth, ears = self.heads(); E = ears.reshape(-1, 3)
        srcs = []                                                # (종류, 키, 음원 위치)
        if voices is not None:
            for k in np.nonzero(np.abs(voices).max(1) > 0)[0]: srcs.append(('v', int(k), mouth[k], voices[k].astype(float)))
        rows = np.asarray(impacts) if len(impacts) else np.zeros((0, 30))
        if len(rows):                                            # 차폐(A51): 들리지 않는 것, 이 10 ms의 가장 큰 소리보다 20 dB 넘게 작은 것은 빼고 큰 것 MAX_IMPACTS개까지
            Pp = rows[:, 4:7]; rmin = np.maximum(np.linalg.norm(E[None] - Pp[:, None], axis=2).min(1), 0.1)
            lvl = P_REF * rows[:, 11] / rmin; ok = lvl >= max(P_MIN, 0.1 * lvl.max())
            rows = rows[ok][np.argsort(-lvl[ok])][:MAX_IMPACTS]
        for row in rows:
            a, b = int(row[2]), int(row[3]); J = float(row[11]); P = np.asarray(row[4:7], float)
            names, sizes, masses = [], [], []
            for bid in (a, b):
                nm, sz, ms = self._body_sound(bid); names.append(nm); sizes.append(sz); masses.append(ms)
            if not any(names): continue
            start = int(row[0]); self.log.append((start, a, b, J))
            srcs.append(('i', ((w.seed, start, min(a, b), max(a, b)), names, sizes, min(masses), J, start * TICK_SAMPLES), P, None))
        job = dict(s0=s0, tick=tick_end, voices=[], impacts=[])
        if srcs:
            S = np.array([x[2] for x in srcs]); O = np.repeat(S, len(E), 0); T = np.tile(E, (len(S), 1))
            ignore = np.array(sorted(w.agent_body_set()), np.uint32)   # 사람 몸은 소리를 막지 않는 것으로 본다(A49)
            d = T - O; r = np.maximum(np.linalg.norm(d, axis=1), 0.1)
            O1 = O + d / r[:, None] * 0.01                           # 충돌점은 표면 위의 점이다: 1 cm 귀 쪽에서 쏜다
            frac, hit = w.core.cast_rays(O1, T, ignore)
            frac = np.where(frac * r < 5e-3, 1.0, frac)            # 닿은 물체 안에서 시작해 바로 맞은 것은 막힘이 아니다
            Tair = w.air.T_at(E.mean(0)); c = 331.3 * math.sqrt(Tair / 273.15)
            delta = np.zeros(len(O))
            for i in np.nonzero(frac < 1.0)[0]:
                if r[i] > 64.0: continue
                o = w.body_obj.get(int(hit[i])); Pq = O1[i] + frac[i] * (T[i] - O1[i])
                top = (w.mesh_world(o)[0][:, 2].max() if o is not None and 'V' in w.geom.get(o) else Pq[2] + 1.0) + 0.01
                Q = np.array([Pq[0], Pq[1], max(top, Pq[2])]); delta[i] = np.linalg.norm(Q - O[i]) + np.linalg.norm(T[i] - Q) - r[i]
            H = ears.mean(1); ax = (ears[:, 0] - ears[:, 1]) / np.linalg.norm(ears[:, 0] - ears[:, 1], axis=1, keepdims=True)   # 머리 중심, 왼귀 바깥 축
            for si, (kind, key, pos, wave) in enumerate(srcs):
                u = pos - H; u = u / np.maximum(np.linalg.norm(u, axis=1, keepdims=True), 1e-9); ct = (u * ax).sum(1)   # 머리 그림자 각 cos θ(왼귀 +, 오른귀 −)
                paths = [(j, e, float(r[si * len(E) + 2 * j + e]), c, float(delta[si * len(E) + 2 * j + e]), float(ct[j] if e == 0 else -ct[j])) for j in range(n) for e in range(2)
                         if r[si * len(E) + 2 * j + e] <= 64.0]   # 상세 영역 밖(P04)은 듣지 않는다
                if kind == 'v': job['voices'].append((key, wave, paths))
                else: job['impacts'].append((key, paths))
        self.jobs.append(job); self.jobs = self.jobs[-100:]; self.last_job = job
        return job

    def step(self, tick_end, voices=None, impacts=()):
        job = self.plan(tick_end, voices, impacts)
        if self.remote: return
        if self.renderer is None or self.renderer.buf.shape[0] != len(self.w.agents): self.renderer = Renderer(len(self.w.agents))
        self.out = self.renderer.render(job)
