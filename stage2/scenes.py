"""두 엔진이 같이 읽는 장면 상수(버리는 코드). 엔진 코드는 여기에 넣지 않는다."""
import math, random

G = 9.81
DTS = [0.020, 0.010, 0.005, 0.002, 0.001]
BOX = 0.2            # 상자 한 변 [m]
RHO = 2650.0         # 화강암 밀도 [kg/m3]
MU = 0.5
SLIDE_SPEEDS = [2.0, 3.5]
INCLINE = math.radians(15.0)
BULLET_R, BULLET_V, PLATE_T = 0.01, 10.0, 0.02
DROP_R, DROP_H = 0.1, 0.5
E_TARGETS = [0.5, 0.1, 0.05]
STEEL = 7850.0


PIT = 0.035          # 조각을 담는 구덩이의 안쪽 반폭 [m]


def fragments(n=60, seed=0):
    """3 mm~2 cm 조각: (반치수 xyz, 위치 xyz). 가장 긴 변이 로그 균등.
    3x3 격자(간격 22 mm)로 층층이 놓아 처음에 서로 겹치지 않는다(첫 판은 겹쳐서 튀어 흩어졌다)."""
    r = random.Random(seed)
    out = []
    for i in range(n):
        L = math.exp(r.uniform(math.log(0.003), math.log(0.02)))
        half = [L / 2, L / 2 * r.uniform(0.5, 1.0), L / 2 * r.uniform(0.3, 1.0)]
        pos = [(i % 3 - 1) * 0.022, (i // 3 % 3 - 1) * 0.022, 0.012 + 0.022 * (i // 9)]
        out.append((half, pos))
    return out


def pit_walls(h=0.1, t=0.01):
    """구덩이 벽 4개: (반치수, 위치)."""
    a = PIT + t
    return [([t, a + t, h], [a, 0, h]), ([t, a + t, h], [-a, 0, h]), ([a + t, t, h], [0, a, h]), ([a + t, t, h], [0, -a, h])]


def bullet_starts(dt, n=5):
    """한 스텝 이동 거리 안에서 시작 위상 n개. 판정은 최악값(첫 판은 위상 하나라 우연히 막히는 경우가 있었다)."""
    return [-0.2 - k * BULLET_V * dt / n - 0.0007 for k in range(n)]


def stone_points(seed, size=0.1, n=24):
    """볼록 돌 하나의 점 구름(껍질은 엔진 쪽에서 만든다)."""
    r = random.Random(seed)
    return [[r.gauss(0, size / 4) for _ in range(3)] for _ in range(n)]


def pile(n=200, seed=0):
    """질문 9의 혼돈 장면: 상자와 구 n개를 쏟는다. (종류, 반치수|반지름, 위치)."""
    r = random.Random(seed)
    out = []
    for i in range(n):
        kind = 'box' if i % 2 == 0 else 'sphere'
        size = r.uniform(0.02, 0.06)
        pos = [(i % 6 - 2.5) * 0.15 + r.uniform(-0.01, 0.01), (i // 6 % 6 - 2.5) * 0.15 + r.uniform(-0.01, 0.01), 0.1 + 0.15 * (i // 36)]
        out.append((kind, size, pos))
    return out


# ---- P03 기준 장면 ----
TER_N, TER_HALF = 257, 64.0          # 128 m 정사각, 0.5 m 격자
CAMP_R = 12.0                        # 야영지 반경: 평평(높이 0)


def terrain(x, y):
    """지형 높이 [m]. 야영지(반경 12 m) 안은 0, 밖은 +-0.4 m 굴곡."""
    import numpy as np
    f = 0.3 * np.sin(x / 7.0) * np.cos(y / 9.0) + 0.1 * np.sin(x / 2.3 + y / 3.1)
    r = np.hypot(x, y)
    w = np.clip((r - CAMP_R) / 4.0, 0.0, 1.0)
    return f * w


def terrain_grid():
    import numpy as np
    xs = np.linspace(-TER_HALF, TER_HALF, TER_N)
    X, Y = np.meshgrid(xs, xs)          # 행 = y, 열 = x
    return xs, terrain(X, Y)


AGENTS = [(3.0 * math.cos(2 * math.pi * k / 8), 3.0 * math.sin(2 * math.pi * k / 8)) for k in range(8)]
ARM = dict(shoulder_z=1.35, shoulder_y=0.22, upper=0.30, fore=0.27, hand=[0.05, 0.025, 0.08])


def p03_awake(seed=1):
    """깨어 있는 물체 200개: (종류, 크기, 위치). stone = 볼록 돌(점 구름 시드), frag = 작은 상자, stick = 캡슐(반지름, 반길이)."""
    r = random.Random(seed)
    out = []
    for i in range(200):
        ang, rad = r.uniform(0, 2 * math.pi), r.uniform(0.5, 6.0)
        x, y = rad * math.cos(ang), rad * math.sin(ang)
        if i < 8:   # 개체 i의 오른손이 처음부터 쥔 돌: 손 바로 아래
            ax, ay = AGENTS[i]
            out.append(('stone', (1000 + i, 0.06), [ax, ay + ARM['shoulder_y'], ARM['shoulder_z'] - ARM['upper'] - ARM['fore'] - 0.04 - ARM['hand'][2] - 0.045]))
        elif i < 100:
            out.append(('stone', (1000 + i, r.uniform(0.04, 0.12)), [x, y, 0.15]))
        elif i < 160:
            L = r.uniform(0.005, 0.02); out.append(('frag', [L, L * 0.7, L * 0.4], [x, y, 0.05]))
        else:
            out.append(('stick', [r.uniform(0.01, 0.025), r.uniform(0.2, 0.6)], [x, y, 0.06]))
    return out


def p03_sleeping(n=5000, seed=2):
    """잠든 물체: (반치수, 위치). 야영지 밖 120 m 영역에 흩어 놓는다."""
    r = random.Random(seed)
    out = []
    while len(out) < n:
        x, y = r.uniform(-60, 60), r.uniform(-60, 60)
        if math.hypot(x, y) < CAMP_R + 2: continue
        a = r.uniform(0.05, 0.15)
        out.append(([a, a * r.uniform(0.6, 1.0), a * r.uniform(0.4, 0.8)], [x, y, float(terrain(x, y)) + a * 0.8 + 0.01]))
    return out


# 팔 관절 6개: 어깨(x, y, z), 팔꿈치(y), 손목(x, y). 목표각 = A sin(2 pi f t + phi)
ARM_AXES = [(1, 0, 0), (0, 1, 0), (0, 0, 1), (0, 1, 0), (1, 0, 0), (0, 1, 0)]


def arm_target(k, side, j, t):
    return 0.6 * math.sin(2 * math.pi * (0.5 + 0.13 * j + 0.07 * k) * t + 1.3 * j + 0.9 * side)


def torso_vel(k, t):
    """몸통 목표 속도: 야영지 안에서 천천히 원을 그린다(0.5 m/s)."""
    a = 0.3 * t + 2 * math.pi * k / 8
    return 0.5 * -math.sin(a), 0.5 * math.cos(a), 0.2 * math.sin(0.5 * t + k)


# ---- 질문 12: 누르며 움직이기 ----
GRIND_STONE = [0.04, 0.03, 0.02]     # 갈돌 반치수
SLAB = [0.25, 0.15, 0.03]            # 고정 판 반치수, 윗면 z = 0.06 + 0.03
SLAB_POS = [0.35, 0.0, 0.06]
PRESS_F, STROKE, STROKE_V, N_STROKES = 20.0, 0.10, 0.2, 100


def stroke_x(t):
    """왕복 삼각파: 진폭 STROKE/2, 속도 STROKE_V. 한 왕복 = 2*STROKE/STROKE_V 초."""
    T = 2 * STROKE / STROKE_V
    ph = (t % T) / T
    return SLAB_POS[0] + (STROKE * (2 * ph) - STROKE / 2 if ph < 0.5 else STROKE / 2 - STROKE * (2 * ph - 1)), (STROKE_V if ph < 0.5 else -STROKE_V)


# ---- 질문 13: 끈 ----
ROPE_N, ROPE_SEG, ROPE_R, ROPE_RHO = 30, 0.01, 0.002, 1300.0      # 마디 수, 마디 길이, 반지름, 밀도(젖은 섬유 어림, 미검증)
HANDLE_R, HANDLE_Z = 0.015, 0.5                                     # 자루(x축 원기둥) 반지름, 높이
TIP_M = 0.2
WIND_T = 20.0                                                       # 감을 때 당긴 힘 [N] (L2 감기 인자)


def rope_start():
    """끈의 첫 마디 위치: 자루 꼭대기 바로 위에서 y 방향으로 늘어놓는다(떨어지며 자루에 걸린다)."""
    return [0.0, -ROPE_N * ROPE_SEG / 2, HANDLE_Z + HANDLE_R + ROPE_R + 0.001]


def wrap_angle(points):
    """자루 축(x) 둘레로 끈이 감긴 각 [rad]: 자루 표면에서 3 mm 안에 있는 이웃 점 쌍의 각도 변화를 더한다."""
    import numpy as np
    P = np.asarray(points)[:, 1:] - [0.0, HANDLE_Z]
    r = np.linalg.norm(P, axis=1)
    near = r < HANDLE_R + ROPE_R + 0.003
    ang = np.unwrap(np.arctan2(P[:, 1], P[:, 0]))
    return float(sum(abs(ang[i + 1] - ang[i]) for i in range(len(P) - 1) if near[i] and near[i + 1]))


def capstan_strength(theta, mu=0.5):
    """감긴 결합의 강도 [N]: 캡스턴 식 T_hold = T_wind (e^{mu theta} - 1). 끈의 인장 강도 상한은 아직 넣지 않았다."""
    import math
    return WIND_T * (math.exp(mu * theta) - 1.0)
