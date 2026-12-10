"""몸 겉모습(A134, 그리기 전용): 충돌 형상과 같은 모양을 촘촘한 삼각형으로 다시 나눠 칸마다 색을 칠한다. 물리·감각 자리는 그대로다.
몸통·팔은 같은 반지름·축의 해석 캡슐, 손·토끼·사슴·표범은 같은 상자(꼭짓점이 충돌 겉면 위, A2). 형상이 상자·캡슐이 아니면(잘린 사체) None.
몸통 위 반구(목 위)는 고개 좌우를 따라 도는 따로 조각('head'): 축 대칭이라 돌려도 겉면 그대로다. 먹는 입은 몸통에 붙어 돌지 않는다('mouth', 0.5 mm 띄움).
색은 한 장의 팔레트 무늬(칸마다 한 색)로 그려 몸체 조각마다 렌더 메시 하나다."""
import numpy as np
from ..i_interface import body_spec as bs
from ..m_matter.materials import SKIN
from ..g_ecology.animals import SPECIES

def _mul(c, k): return tuple(float(x) * k for x in c)

HAIR, EYE, LIP = (0.16, 0.11, 0.08), (0.10, 0.07, 0.06), (0.62, 0.38, 0.33)
EAR_IN, EAR_RIM, NOSE = _mul(SKIN, 0.80), _mul(SKIN, 0.90), _mul(SKIN, 0.90)
EAR_COLORS = (EAR_IN, SKIN, EAR_RIM)
SKIN_GAP, SKIN_TIP = _mul(SKIN, 0.72), _mul(SKIN, 0.92)
HIDE = dict(top=(0.56, 0.41, 0.27), bottom=(0.40, 0.29, 0.19), belt=(0.30, 0.24, 0.15), shoe=(0.24, 0.17, 0.11), seam=(0.24, 0.174, 0.114), sleeve=0.12)   # 가죽옷
HARE = dict(fur=(0.52, 0.45, 0.36), belly=(0.84, 0.80, 0.72), ear=(0.60, 0.54, 0.46), ear_tip=(0.10, 0.09, 0.08), tail=(0.95, 0.94, 0.92),
            tail_top=(0.12, 0.10, 0.09), nose=(0.45, 0.30, 0.30), iris=(0.70, 0.52, 0.25))
DEER = dict(fur=(0.56, 0.38, 0.24), belly=(0.86, 0.79, 0.66), leg=_mul((0.56, 0.38, 0.24), 0.72), back=_mul((0.56, 0.38, 0.24), 0.8),
            rump=(0.95, 0.93, 0.88), tail=(0.20, 0.14, 0.10), muzzle=(0.13, 0.10, 0.09), chin=(0.92, 0.90, 0.86))
LEOPARD = dict(fur=(0.78, 0.60, 0.33), spot=(0.12, 0.10, 0.08), belly=(0.90, 0.86, 0.76), nose=(0.42, 0.28, 0.26), ear=(0.20, 0.16, 0.12))   # 황갈 바탕에 검은 점, 흰 배(A141)
BASE = list(dict.fromkeys([SKIN, HAIR, EYE, LIP, *EAR_COLORS, NOSE, SKIN_GAP, SKIN_TIP, *[v for v in HIDE.values() if isinstance(v, tuple)],
                           *HARE.values(), *DEER.values(), *LEOPARD.values()]))
# 사람마다 다른 겉모습(A135 4-나): 윗옷 4 × 아랫옷 3 × 머리카락 3 × 피부 톤 3. 자연 범위(가죽 무두질·황토 물들임, 검정·갈색 머리) 안에서 고른다.
# 사람 번호 i의 묶음 = (윗옷 i % 4, 아랫옷 i % 3, 머리카락 i // 4 % 3, 톤 i // 12 % 3): 처음 12명은 윗옷·아랫옷 짝이 모두 다르고 0번은 기본 색
TOPS = (HIDE['top'], (0.33, 0.22, 0.14), (0.74, 0.63, 0.47), (0.55, 0.27, 0.17))      # 황갈색, 짙은 갈색, 밝은 담황색, 붉은 황토
BOTTOMS = (HIDE['bottom'], (0.22, 0.17, 0.12), (0.58, 0.48, 0.35))
HAIRS = (HAIR, (0.06, 0.05, 0.05), (0.32, 0.21, 0.12))
TONES = (1.0, 0.82, 1.12)
SKINS = {SKIN, *EAR_COLORS, NOSE, SKIN_GAP, SKIN_TIP}
LOOKS = [dict(top=TOPS[i % 4], bottom=BOTTOMS[i % 3], hair=HAIRS[i // 4 % 3], tone=TONES[i // 12 % 3]) for i in range(36)]


def _look_color(c, L):
    if c == HIDE['top']: return L['top']
    if c == HIDE['bottom']: return L['bottom']
    if c == HAIR: return L['hair']
    if c in SKINS and L['tone'] != 1.0: return tuple(min(1.0, round(x * L['tone'], 4)) for x in c)
    return c


PALETTE = list(dict.fromkeys(BASE + [_look_color(c, L) for L in LOOKS for c in BASE]))
PAL = np.array(PALETTE, float); IDX = {c: i for i, c in enumerate(PALETTE)}
LOOK_MAP = np.array([[IDX[_look_color(c, L)] for c in PALETTE[:len(BASE)]] + list(range(len(BASE), len(PALETTE))) for L in LOOKS])   # 묶음마다 기본 색 번호 → 그 사람 색 번호
H_TOP = bs.TORSO['z'] + bs.TORSO['half_len'] + bs.TORSO['radius']       # 선 몸통 꼭대기 땅 위 1.58 m: 칠은 꼭대기에서 잰 거리로 정한다
TOL = 1e-3                                                            # 충돌 겉면에서 벗어나도 되는 거리(A2 약 1 mm)
LIE_M = np.array([[0, 0, 1], [0, -1, 0], [1, 0, 0]], float)          # 누운 몸통: 기준 좌표(축 z, 앞 x) → 몸체(축 x, 얼굴 위 z)


def _pick(conds, cols, default):
    """조건 순서대로 첫 참의 색 번호(np.select)."""
    return np.select(conds, [np.full(len(conds[0]), IDX[c]) for c in cols], IDX[default]) if conds else np.full(0, IDX[default])


def _grid(G, N):
    """꼭짓점 격자 G(i, j, 3)·법선 N → 칸마다 삼각형 둘(바깥에서 반시계), 칸 가운데."""
    a, b, c, d = G[:-1, :-1], G[:-1, 1:], G[1:, 1:], G[1:, :-1]
    na, nb, nc, nd = N[:-1, :-1], N[:-1, 1:], N[1:, 1:], N[1:, :-1]
    T = np.concatenate([np.stack([a, b, c], -2).reshape(-1, 3, 3), np.stack([a, c, d], -2).reshape(-1, 3, 3)])
    Nn = np.concatenate([np.stack([na, nb, nc], -2).reshape(-1, 3, 3), np.stack([na, nc, nd], -2).reshape(-1, 3, 3)])
    C = np.tile(((a + b + c + d) / 4).reshape(-1, 3), (2, 1))
    keep = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1) > 1e-12   # 극의 퇴화 삼각형
    return T[keep], Nn[keep], C[keep]


def _capsule(r, hl, n_az, ring, ring_low, cuts=(), n_az_low=None, top_too=True):
    """z축 캡슐(반지름 r, 원기둥 반길이 hl). cuts: 고리를 꼭 두는 z(색 경계). 반환 [(삼각형, 법선, 칸 가운데)]: 아래(원기둥까지), 위 반구.
    n_az_low: 아래 둘레 칸 수(없으면 n_az). top_too=False면 위 반구는 None."""
    def dome(lo, hi, step, sign):
        n = max(2, int(np.ceil((hi - lo) * r / step)))
        a = set(np.linspace(lo, hi, n + 1)) | {float(np.arcsin(np.clip((z - sign * hl) / r, -1, 1))) for z in cuts if (z - sign * hl) * sign > 0}
        return sorted(x for x in a if lo <= x <= hi)
    ab = dome(-np.pi / 2, 0.0, ring_low, -1); at = dome(0.0, np.pi / 2, ring, 1)
    zc = sorted(set(np.linspace(-hl, hl, max(2, int(np.ceil(2 * hl / 0.05)) + 1))) | {float(z) for z in cuts if -hl < z < hl})
    low = [(r * np.cos(x), -hl + r * np.sin(x)) for x in ab] + [(r, z) for z in zc[1:]]
    top = [(r * np.cos(x), hl + r * np.sin(x)) for x in at]
    out = []
    for prof, n in ((low, n_az_low or n_az), (top, n_az))[:2 if top_too else 1]:
        ph = (np.arange(n + 1) + 0.5) * 2 * np.pi / n                    # 앞(+x)이 칸 가운데
        rho, z = np.array(prof).T
        G = np.stack([rho[:, None] * np.cos(ph), rho[:, None] * np.sin(ph), np.repeat(z[:, None], len(ph), 1)], -1)
        A = G.copy(); A[..., :2] = 0; A[..., 2] = np.clip(G[..., 2], -hl, hl); N = G - A; N /= np.linalg.norm(N, axis=-1, keepdims=True)
        out.append(_grid(G, N))
    return out if top_too else out + [None]


def _box(h, cell):
    """상자(반폭 h) 겉면을 칸 cell로 나눈다(축마다 칸 수 홀수: 가운데 줄이 칸 가운데)."""
    n = [int(np.ceil(2 * x / cell)) | 1 for x in h]; Ts, Ns, Cs = [], [], []
    for a in range(3):
        u, v = (a + 1) % 3, (a + 2) % 3
        for s in (1, -1):
            V, U = np.meshgrid(np.linspace(-h[v], h[v], n[v] + 1), np.linspace(-h[u], h[u], n[u] + 1), indexing='ij')   # 첫 첨자 v(위), 둘째 u(오른쪽): 바깥에서 반시계
            G = np.zeros(U.shape + (3,)); G[..., u] = U; G[..., v] = V; G[..., a] = s * h[a]
            if s < 0: G = G[:, ::-1]                                    # 뒷면은 감는 방향을 뒤집는다
            N = np.zeros_like(G); N[..., a] = s
            T, Nn, C = _grid(G, N); Ts.append(T); Ns.append(Nn); Cs.append(C)
    return np.concatenate(Ts), np.concatenate(Ns), np.concatenate(Cs)


def _part(T, N, idx, M=None, c=None, look=0):
    idx = LOOK_MAP[look][idx]
    if M is not None: T = T @ M.T; N = N @ M.T
    if c is not None: T = T + c
    return dict(tris=T.astype(np.float32), normals=N.astype(np.float32), color=PAL[idx], uv=np.stack([(idx + 0.5) / len(PALETTE), np.full(len(idx), 0.5)], 1).astype(np.float32))


def _head(C):
    x, y, ay, h = C[:, 0], C[:, 1], np.abs(C[:, 1]), C[:, 2]
    e = np.hypot(x / 0.02, (h - 1.545) / 0.033); side = ay > 0.06
    return _pick([(x > 0) & (np.hypot(ay - 0.032, h - 1.55) < 0.011), (x > 0) & (h > 1.566) & (h < 1.574) & (np.abs(ay - 0.034) < 0.016),
                  side & (e < 0.45), side & (e < 0.8), side & (e < 1.0),
                  (h > 1.574) | ((x < 0.01) & (h > 1.44)) | ((x < 0.06) & side & (h > 1.50)), (x > 0) & (ay < 0.010) & (h > 1.495) & (h < 1.525)],
                 [EYE, HAIR, EAR_IN, SKIN, EAR_RIM, HAIR, NOSE], SKIN)


def _mouth(C): return (C[:, 0] > 0) & (np.abs(C[:, 1]) < 0.022) & (C[:, 2] > 1.462) & (C[:, 2] < 1.471)


def _torso_body(C, bottom_h, L=HIDE):
    ay, h = np.abs(C[:, 1]), C[:, 2]
    return _pick([h >= 0.95, h >= 0.91, h < bottom_h + 0.11, (ay < 0.008) & (h < 0.80)],     # 둥근 깃(V 깃은 5 cm 고리에서 계단이 졌다)
                 [L['top'], L['belt'], L['shoe'], L['seam']], L['bottom'])


_HEADS = {}


def _torso(r, hl, M, c, look=0):
    """몸통 캡슐 겉모습. 칠은 땅 위 높이 h(선 몸통과 같은 꼭대기 기준)로 정한다. M이 있으면(누움) 머리를 나누지 않는다."""
    dz = H_TOP - (hl + r)                                               # 기준 z → 높이 h
    bottom = -hl - r + dz; cuts = [z - dz for z in (0.80, 0.91, 0.95, bottom + 0.11, 1.462, 1.471)]
    key = (round(r, 6), round(float(c[2]) + hl, 6), look)               # 위 반구 자리(몸체 좌표, 쪼그려도 같다)와 겉모습 묶음
    cached = M is None and key in _HEADS
    (Tl, Nl, Cl), top = _capsule(r, hl, 64, 0.01, 0.06, cuts, n_az_low=32, top_too=not cached)   # 칸 2배(A143: 사람 한 명 삼각형 32,854 → 9,860)
    H = lambda C: C + [0, 0, dz]; il = _torso_body(H(Cl), bottom)
    if not cached: Tt, Nt, Ct = top; it = _head(H(Ct)); m = _mouth(H(Ct))
    if M is None:                                                        # 고개 조각·입은 같은 자리면 같은 것을 돌려준다(렌더가 다시 쓴다)
        if not cached: _HEADS[key] = (_part(Tt, Nt, it, None, c, look), _part(Tt[m] + 0.0005 * Nt[m], Nt[m], np.full(int(m.sum()), IDX[LIP]), None, c, look))
        head, mouth = _HEADS[key]
    if M is not None:                                                    # 누움: 한 조각, 입은 그대로 칠한다
        it = np.where(m, IDX[LIP], it)
        return dict(body=_part(np.concatenate([Tl, Tt]), np.concatenate([Nl, Nt]), np.concatenate([il, it]), M, c, look), head=None, mouth=None)
    return dict(body=_part(Tl, Nl, il, None, c, look), head=head, mouth=mouth)    # 입은 머리 겉면 0.5 mm 밖(A2의 1 mm 안)


def _arm(kind, r, hl, c, look=0):
    top = hl + r; cuts = [top - HIDE['sleeve']] if kind == 'upper' else []
    (Tl, Nl, Cl), (Tt, Nt, Ct) = _capsule(r, hl, 16, 0.02, 0.02, cuts)   # 둘레 16칸: 12칸은 아래팔 겉넓이가 2.3% 작았다(A2 2% 기준)
    T, N, C = np.concatenate([Tl, Tt]), np.concatenate([Nl, Nt]), np.concatenate([Cl, Ct])
    idx = _pick([C[:, 2] > top - HIDE['sleeve']], [HIDE['top']], SKIN) if kind == 'upper' else np.full(len(C), IDX[SKIN])
    return dict(body=_part(T, N, idx, None, c, look), head=None, mouth=None)


def _hand(C, h):
    x, ay, z = C[:, 0], np.abs(C[:, 1]), C[:, 2]; eps = 1e-6
    gap = (z < -h[2] + 0.07) & (ay > h[1] - eps) & np.any([np.abs(x - g) < 0.0024 for g in (-0.025, 0.0, 0.025)], 0)
    return _pick([gap, z < -h[2] + eps], [SKIN_GAP, SKIN_TIP], SKIN)


def _hare(C, h):
    x, y, ay, z = C[:, 0], C[:, 1], np.abs(C[:, 1]), C[:, 2]; a, b, c = h; e = 1e-6; S = HARE; d = np.hypot(x - 0.07, z - 0.022)
    return _pick([(x > a - e) & (ay < 0.012) & (z > -0.004) & (z < 0.012), (ay > b - e) & (d < 0.008), (ay > b - e) & (d < 0.012),
                  (z > c - e) & (ay > 0.010) & (ay < 0.028) & (x < -0.05) & (x > -0.07), (z > c - e) & (ay > 0.010) & (ay < 0.028) & (x < 0.06) & (x > -0.07),
                  (x < -a + e) & (ay < 0.026) & (z > 0.030), (x < -a + e) & (ay < 0.026) & (z > -0.012), z < -0.022],
                 [S['nose'], EYE, S['iris'], S['ear_tip'], S['ear'], S['tail_top'], S['tail'], S['belly']], S['fur'])


def _deer(C, h):
    x, ay, z = C[:, 0], np.abs(C[:, 1]), C[:, 2]; a, b, c = h; e = 1e-6; S = DEER
    leg = (z < -0.10) & (((x > 0.28) & (x < 0.40)) | ((x > -0.42) & (x < -0.30)))
    return _pick([(x < -a + e) & (ay < 0.02) & (z > 0.0), (x < -a + e) & (ay < 0.09) & (z > -0.08),
                  (x > a - e) & (ay < 0.045) & (z > -0.06) & (z < 0.03), (x > a - e) & (ay < 0.06) & (z <= -0.06),
                  (ay > b - e) & (np.hypot(x - 0.40, z - 0.09) < 0.014), (ay > b - e) & leg, (z > c - e) & (ay < 0.03), z < -0.095],
                 [S['tail'], S['rump'], S['muzzle'], S['chin'], EYE, S['leg'], S['back'], S['belly']], S['fur'])


def _spots(C, g, r):
    """둥근 점: 간격 g 격자마다 흔든 점 하나, 반지름 r 공 안의 칸(겉면을 자른 자리가 둥근 점, 넓이 몫 ≈ 4πr³/3g³). 칸 자리의 고정 함수라 그릴 때마다 같다."""
    L0 = np.floor(C / g); d = np.full(len(C), np.inf)
    for off in np.array(np.meshgrid([-1, 0, 1], [-1, 0, 1], [-1, 0, 1])).reshape(3, -1).T:
        L = L0 + off; j = np.stack([np.modf(np.abs(np.sin(L @ k)) * 43758.5453)[0] for k in ([12.99, 78.23, 37.72], [39.35, 11.13, 83.15], [73.16, 52.24, 19.87])], 1)
        d = np.minimum(d, np.linalg.norm(C - (L + 0.2 + 0.6 * j) * g, axis=1))
    return d < r


def _leopard(C, h):
    x, y, ay, z = C[:, 0], C[:, 1], np.abs(C[:, 1]), C[:, 2]; a, b, c = h; e = 1e-6; S = LEOPARD
    spot = _spots(C, 0.06, 0.024)
    return _pick([(x > a - e) & (ay < 0.025) & (z > -0.02) & (z < 0.02), (x > a - e) & (ay > 0.025) & (ay < 0.055) & (z > 0.045) & (z < 0.075),
                  (z > c - e) & (x > a - 0.07) & (ay > 0.05) & (ay < 0.09), (x < -a + e) & (z < -0.06), z < -c + 0.04, spot & (x < a - e)],
                 [S['nose'], EYE, S['ear'], S['spot'], S['belly'], S['spot']], S['fur'])


BOXES = dict(hand=(_hand, 0.01, bs.HAND['half']), hare=(_hare, 0.012, SPECIES['hare']['half']), deer=(_deer, 0.03, SPECIES['deer']['half']),
             leopard=(_leopard, 0.02, SPECIES['leopard']['half']))   # 칠, 칸 크기, 반폭(다르면 잘린 몸)


def parts(kind, tris):
    """칸 종류 kind('torso' 'upper' 'fore' 'hand' 'hare' 'deer' 'leopard', 사람 몸은 '/묶음 번호'를 붙일 수 있다: 'torso/3')와 충돌 형상 삼각형(몸체 좌표, (n, 3, 3)) → {'body','head','mouth': 조각 또는 None}.
    조각 = tris(몸체 좌표)·normals·color(칸마다 색)·uv(팔레트). 형상이 맞지 않으면 None(그때는 예전처럼 한 색으로 그린다)."""
    kind, _, lk = kind.partition('/'); look = int(lk) % len(LOOKS) if lk else 0
    P = np.asarray(tris, float).reshape(-1, 3)
    if not len(P): return None
    lo, hi = P.min(0), P.max(0); c = (lo + hi) / 2; ext = hi - lo
    if kind in BOXES:
        h = ext / 2; on = np.abs(np.abs(P - c) - h) < 1e-4                # 모든 꼭짓점이 상자 겉면, 모든 삼각형이 한 면 위
        T = np.asarray(tris, float); face = np.abs(np.abs(T - c) - h) < 1e-4
        paint, cell, half = BOXES[kind]
        if not on.any(1).all() or not face.all(1).any(1).all() or np.abs(c[:2]).max() > 1e-4 or np.abs(h - half).max() > 1e-4: return None
        Tb, Nb, Cb = _box(h, cell)
        return dict(body=_part(Tb, Nb, paint(Cb, h), None, c, look), head=None, mouth=None)
    ax = int(np.argmax(ext)); o = [i for i in range(3) if i != ax]
    if kind != 'torso' and ax != 2 or ax not in (0, 2) or np.abs(c[o]).max() > 1e-4: return None
    r = float(np.max(np.linalg.norm(P[:, o] - c[o], axis=1))); hl = ext[ax] / 2 - r
    Q = np.tile(c, (len(P), 1)); Q[:, ax] += np.clip(P[:, ax] - c[ax], -hl, hl)
    if hl <= 0 or np.abs(np.linalg.norm(P - Q, axis=1) - r).max() > TOL: return None
    if kind == 'torso': return _torso(r, hl, LIE_M if ax == 0 else None, c, look)
    return _arm(kind, r, hl, c, look)


def merge(*ps):
    """조각 여럿을 한 조각으로(렌더 메시 하나: 새 메시는 하나마다 고정 비용이 든다)."""
    ps = [p for p in ps if p is not None and len(p['tris'])]
    return {k: np.concatenate([p[k] for p in ps]) for k in ('tris', 'normals', 'color', 'uv')}


def head_q(q, yaw):
    """몸통 자세 q(w, x, y, z) 뒤에 몸통 z축 둘레로 yaw(고개 좌우, + 왼쪽)."""
    w, x, y, z = q; c, s = np.cos(yaw / 2), np.sin(yaw / 2)
    return np.array([w * c - z * s, x * c + y * s, y * c - x * s, z * c + w * s], np.float32)
