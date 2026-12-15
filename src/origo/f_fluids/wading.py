"""개체 몸과 물(A102): 물속 걷기 속도, 깊은 물에 뜨기, 마시기.
- 걷기 상한(I05 확장): 발밑 수심 d, 흐름 속도 v에서 V = 0.53 M^−0.19 m/s, M = d²/2 + v²d/g(단위 폭 비력, Bernardini et al. 2017·
  Postacchini et al. 2018: 수조에서 사람이 가장 빠르게 걸은 속도. d 0.1 m 1.45, 0.4 m 0.86, 0.9 m 0.63 m/s).
- 뜨기: 수심이 FLOAT_D(눈이 수면 위 EYE_ABOVE에 오는 깊이, 약 턱 높이)를 넘으면 몸통을 들어 눈을 수면 위 EYE_ABOVE에 두고(물을 헤친다)
  속도 상한은 그 깊이의 걷기 상한(약 0.53 m/s, 느린 평영)이다. shortcut: 헤엄은 저절로다(B가 고를 수 없다, 몸 수준 결정 B 9절 4 전까지).
- 마시기(B BP2): 먹기 명령(eat)이 켜진 제어 틱마다 (1) 쥔 그릇 입구 테가 입에서 REACH 안이면 그 물에서, (2) 입이 수면에 닿았거나
  (3) 쪼그려 앉았고 앞 LEAN m 땅의 물 수면이 발밑 땅보다 BANK 넘게 낮지 않으면(엎드려 마신다) 그 칸 지표수에서 RATE kg/s를 꺼내
  개체 몸 계정으로 옮긴다. 먹은 질량·수분이 감각 eaten에 간다. shortcut: 엎드린 몸 자세는 형상에 없다. 몸 계정의 물은 B 생리(땀·오줌)가
  돌려줄 때까지 쌓인다. 물의 더러움·독성은 없다."""
import numpy as np
from ..i_interface import body_spec as bs
from .container import RHO
from ..w_world.terrain import HALF

G = 9.81
EYE_ABOVE = 0.12                       # 뜬 몸: 눈이 수면 위 12 cm(입·코가 물 밖)
FLOAT_D = bs.EYE_Z - EYE_ABOVE         # 1.43 m
MOUTH = np.array([bs.TORSO['radius'], 0.0, bs.EYE_Z - bs.TORSO['z'] - 0.08])   # 몸통 기준 입(눈 8 cm 아래, 몸통 앞 겉)


def mouth_at(w, k, x, R):
    """개체 k의 입(세계): 몸통 기준 MOUTH를 고개 좌우만큼 몸통 z축 둘레로 돌린다(A144). 숙임은 따르지 않는다(얼굴 그림과 같다)."""
    y = float(w.gaze_yaw[k]) if k < len(w.gaze_yaw) else 0.0
    c, s = np.cos(y), np.sin(y)
    return x + R @ np.array([c * MOUTH[0] - s * MOUTH[1], s * MOUTH[0] + c * MOUTH[1], MOUTH[2]])
RATE = 0.01                            # 마시는 속도 kg/s(한 모금 약 22 mL를 2.1 s에, 문헌 어림)
REACH = 0.10                           # 그릇 입구 테(가장 가까운 점)가 입에서 이 안이면 마신다(입술을 테에 댄다)
LEAN, BANK = 0.5, 0.4                  # 쪼그려 엎드리면 입이 앞 0.5 m 땅 높이까지, 발밑 땅보다 0.4 m 낮은 수면까지 닿는다
WET = 0.02                             # 마실 수 있는 물 깊이(축축한 땅은 아니다)


def wade_speed(d, v=0.0):
    """수심 d m, 흐름 v m/s에서 걷기 상한(m/s). 마른 땅이면 inf."""
    if d <= 1e-3: return np.inf
    M = d * d / 2 + v * v * d / G
    return 0.53 * M ** -0.19


SWIM = wade_speed(FLOAT_D)


class BodyWater:
    def __init__(self, world):
        self.w = world; self.depth = np.zeros(0); self.lift = np.zeros(0); self.eye = np.zeros(0); self.eaten = np.zeros((0, 4)); self.taste = np.zeros((0, 4))
        self.eat = np.zeros(0, bool); self.next_bite = np.zeros(0, np.int64)      # 먹기(A103): 다음 입을 물 수 있는 틱
        self.mouth_obj = np.zeros(0, np.int64); self.mouth_depth = np.zeros(0)    # 입 촉각(A127): 입술에 닿은 쥔 물체(−1 없음), 이 틱에 이가 들어간 깊이 m
        self.hulls = {}                                                            # (물체, 형상 revision) → 볼록 껍질 면(입술 닿음)

    @staticmethod
    def account(k): return ('body', 'water', int(k))

    def _water_at(self, p):
        w = self.w
        if w.in_window(p): return w.water
        for sd in w.side.values():
            if w.in_window(p, sd['origin']): return w.dormant[sd['home']]['water'] if sd['home'] in w.dormant else None
        return None

    def _cell(self, p):
        """(물 모듈, j, i, 수면 높이, 수심, 흐름 속도) — 물이 없으면 None."""
        wat = self._water_at(p)
        if wat is None: return None
        s = wat.surf; j, i = s.ij(p[0], p[1]); h = float(s.h[j, i])
        if h <= 1e-3: return None
        u, v = s.hu[j, i] / h, s.hv[j, i] / h
        return wat, int(j), int(i), float(s.z[j, i] + h), h, float(np.hypot(u, v))

    def step(self, dt):
        """제어 틱마다: 개체별 수심·뜸·마시기. 반환: 걷기 상한이나 뜸이 있는 개체가 있나."""
        w = self.w; n = len(w.agents)
        if len(self.depth) != n:
            self.depth = np.zeros(n); self.lift = np.zeros(n); self.eye = np.zeros(n); self.eaten = np.zeros((n, 4)); self.taste = np.zeros((n, 4))
            e = np.zeros(n, bool); m = min(n, len(self.eat)); e[:m] = self.eat[:m]; self.eat = e
            nb = np.zeros(n, np.int64); m = min(n, len(self.next_bite)); nb[:m] = self.next_bite[:m]; self.next_bite = nb
            self.mouth_obj = np.full(n, -1, np.int64); self.mouth_depth = np.zeros(n)
        self.eaten[:] = 0.0; self.taste[:] = 0.0; self.mouth_depth[:] = 0.0
        if not n: return False
        if not hasattr(w, '_torso_ids') or len(w._torso_ids) != n: w._torso_ids = np.array([a['torso'] for a in w.agents], np.uint32)
        X = w.core.poses64(w._torso_ids)
        cap = np.full(n, np.inf); self.depth[:] = 0.0; self.lift[:] = 0.0
        dry_eye = -np.array([bs.EYE_Z - max(0.0, w.core.squat_depth(k)) for k in range(n)]) if w.squatting else np.full(n, -bs.EYE_Z)
        self.eye[:] = dry_eye                                                # 마른 땅: 땅 − 눈
        s = w.water.surf; look = np.zeros(n, bool)
        if s.box is not None:                                                # 첫 창 물이 있는 칸만 자세히(마른 칸은 배열로 건너뛴다)
            ins = (np.abs(X[:, 0] - w.origin[0]) < HALF) & (np.abs(X[:, 1] - w.origin[1]) < HALF); j, i = s.ij(X[:, 0], X[:, 1])
            look |= ins & (s.h[j, i] > 1e-3)
        if w.side: look |= ~((np.abs(X[:, 0] - w.origin[0]) < HALF) & (np.abs(X[:, 1] - w.origin[1]) < HALF))
        look |= self.eat[:n]
        for k in np.nonzero(look)[0]:
            x = X[k, :3]; c = self._cell(x)
            if c is None and not self.eat[k]: continue
            g = w.ground(x[0], x[1]); d = 0.0 if c is None else max(0.0, c[3] - g)
            self.depth[k] = d; self.lift[k] = max(0.0, d - FLOAT_D); cap[k] = wade_speed(min(d, FLOAT_D), 0.0 if c is None else c[5])
            if c is not None: self.eye[k] = c[3] - (x[2] + bs.EYE_Z - bs.TORSO['z'])
            if self.eat[k]:
                Rk = quat(X[k, 3:7]); self._drink(k, x, Rk, g, c, dt)
                from ..c_chem.eating import bite
                e, self.taste[k], self.next_bite[k], self.mouth_depth[k] = bite(w, k, mouth_at(w, k, x, Rk), self.next_bite[k]); self.eaten[k] += e
        from ..c_chem.eating import lips
        for k in range(n):                                                    # 입 촉각: 먹기와 상관없이 입술에 닿은 쥔 물체
            o = lips(w, k, mouth_at(w, k, X[k, :3], quat(X[k, 3:7]))); self.mouth_obj[k] = -1 if o is None else o
        self.cap = cap; was = getattr(self, 'capped', np.zeros(n, bool))
        self.capped = np.isfinite(cap) | (self.lift > 0)
        return bool(self.capped.any() or (len(was) == n and was.any()))        # 물에서 나온 틱에도 한 번 더(상한을 되돌린다)

    def _drink(self, k, x, R, g, c, dt):
        w = self.w; L = w.ledger; acc = self.account(k)
        if acc not in L.index: L.open(acc, 0.0)
        mouth = mouth_at(w, k, x, R); want = RATE * dt; got = 0.0
        cont = w.water.containers
        for h in range(2):                                                  # (1) 쥔 그릇
            b = w.core.gripped(k, h); o = w.body_obj.get(int(b)) if b >= 0 else None
            if o is None or o not in cont.c or got >= want: continue
            Rc, xc = w.body_frame(o); cc = cont.c[o]; V = cc['cav'] @ Rc.T + xc; top = set(int(i) for i in cc['top'])
            E = [(a, b) for a, b in cc['E'] if a in top and b in top]               # 입구 테 = 속 윗면의 모서리
            if E and min(seg_dist(mouth, V[a], V[b]) for a, b in E) <= REACH:
                t = min(want - got, max(0.0, cont.liquid(o)) * RHO)
                if t > 0: L.transfer(cont.account(o), acc, t); got += t
        if got < want:
            cm = self._cell(mouth)                                          # (2) 입이 수면에
            if cm is not None and cm[4] > WET and mouth[2] <= cm[3] + 0.05: got += cm[0].surf.take(cm[1], cm[2], want - got, acc)
        if got < want and w.core.squat_depth(k) >= 0.9 * bs.SQUAT['depth']:   # (3) 쪼그려 엎드려 앞 물에
            f = R[:, 0].copy(); f[2] = 0.0; f /= np.linalg.norm(f) + 1e-12
            p = x + f * LEAN; cp = self._cell(p)
            if cp is not None and cp[4] > WET and cp[3] >= g - BANK: got += cp[0].surf.take(cp[1], cp[2], want - got, acc)
        if got > 0: self.eaten[k] += (got, got, 0.0, 0.0)

    ROWS = ('depth', 'lift', 'eye', 'eaten', 'taste', 'eat', 'next_bite', 'cap', 'capped', 'mouth_obj', 'mouth_depth')   # 개체별 배열(A158: 입 둘은 빠져 있어 죽음 뒤 모두의 입 촉각이 꺼졌다)

    def remove(self, k):
        """개체 k가 빠졌다(뒤 번호가 당겨진다)."""
        for f in self.ROWS:
            v = getattr(self, f, None)
            if v is not None and len(v) > k: setattr(self, f, np.delete(v, k, axis=0))

    def add(self, k):
        """개체 k(마지막)가 들어왔다: 줄을 맞춘 배열에 새 줄(물 밖·입 빔), 다음 step이 채운다(A158: 보충 직후 감각이 모두의 물·맛을 0으로 보냈다)."""
        for f in self.ROWS:
            v = getattr(self, f, None)
            if v is not None and len(v) == k: setattr(self, f, np.concatenate([v, np.full((1, *v.shape[1:]), -1 if f == 'mouth_obj' else np.inf if f == 'cap' else 0, v.dtype)]))

    def state(self): return dict(eat=self.eat.copy(), next_bite=self.next_bite.copy())
    def load(self, st):
        st = st or {}; self.eat = np.asarray(st.get('eat', np.zeros(0, bool)), bool).copy(); self.next_bite = np.asarray(st.get('next_bite', np.zeros(0, np.int64)), np.int64).copy()


def seg_dist(p, a, b):
    t = np.clip((p - a) @ (b - a) / max(float((b - a) @ (b - a)), 1e-12), 0.0, 1.0); return float(np.linalg.norm(p - (a + t * (b - a))))


def quat(q):
    from ..o_optics.scene import quat_mat
    return quat_mat(np.asarray(q, float)[None])[0]
