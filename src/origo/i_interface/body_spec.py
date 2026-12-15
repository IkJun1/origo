"""개체 몸 사양 잠정값(ARCHITECTURE 7.3절, 사람 기준. 사전 지식, 미검증. B 설계 때 확정)."""
import math

TORSO = dict(radius=0.18, half_len=0.5, z=0.9, mass=52.0)          # 몸통 캡슐: 중심 0.9 m, 위 1.58 m
SHOULDER = dict(y=0.22, z=1.35)                                     # 어깨 높이 1.35 m
UPPER = dict(radius=0.04, length=0.30, mass=2.0)
FORE = dict(radius=0.035, length=0.27, mass=1.5)
HAND = dict(half=(0.05, 0.025, 0.08), mass=0.5)                    # 손가락 없는 상자. 로컬 z = 팔 방향, 손바닥 = −z 면
EYE_Z, EAR_GAP = 1.55, 0.18
DRIVE = dict(K=3000.0, D=2 * math.sqrt(3000.0 * 1.0), Fmax=300.0, Pmax=500.0, Kr=60.0, Tmax=30.0,
             grip_F=300.0, grip_T=15.0, grip_reach=0.005, torso_force=800.0, grip_window=0.030, grip_mu=0.8, held_I=1e-4, palm_z=-0.08, hold_k=0.0, swivel_rate=2.0, swivel_T=10.0, grip_break=600.0, grip_fric=200.0, grip_long=0.35, grip_round=0.25, tone=0.3, back=0.6, side=0.7)   # back·side: 뒤·옆 속도 상한 / 앞 상한(A153, 어림)
WALK, RUN, LOAD_LIMIT = 1.4, 5.0, 40.0
THROW = dict(v41=17.5, slope=-9.7, m_lo=0.2, m_hi=0.8)              # 던지기 놓는 속도 상한(A166): 0.41 kg에서 17.5 m/s, 1 kg마다 −9.7 m/s. 서서 던진 숙련 남자 7명 0.206~0.818 kg 24.1~18.2 m/s(van den Tillaar & Ettema 2004 그림 2B)에서 초심자 차 4 m/s(같은 글, 3~5 m/s)를 뺐다


def throw_vmax(m):
    """질량 m kg 물체를 던질 때 놓는 속도 상한 m/s. 잰 범위(0.2~0.8 kg) 밖: 가벼우면 0.2 kg 값, 무거우면 0.8 kg의 운동 에너지 그대로(속도 ∝ 1/√m).
    shortcut: 잰 범위 밖은 어림이다. 아주 가볍거나(조약돌 < 0.2 kg) 무거운 것(> 0.8 kg) 문헌 값을 찾으면 바꾼다."""
    T = THROW; v = lambda x: T['v41'] + T['slope'] * (x - 0.41)
    if m <= T['m_lo']: return v(T['m_lo'])
    if m <= T['m_hi']: return v(m)
    return v(T['m_hi']) * math.sqrt(T['m_hi'] / m)
SQUAT = dict(depth=0.75, rate=0.7, walk=0.3, gap=0.02)              # 쪼그리기(M9, 위임 결정 A69): 몸통을 0.75 m 낮춘다(어깨 0.60 m, 눈 0.80 m). 0.7 m/s로 내려가고, 쪼그려 걷기 0.3 m/s
LIE = dict(depth=0.70, shape=[0.5, 0.18, 0.0, 1.0])                 # 눕기(BD7): 몸통을 0.70 m 낮춰(원점이 땅 위 0.20 m) 캡슐을 앞뒤(몸체 x)로 눕힌다. 걷지 못한다


def torso_capsule(depth):
    """몸통을 depth만큼 낮췄을 때의 캡슐(반길이, 반지름[, 몸체 z 중심 이동]). 맨 아래가 땅 위 gap보다 내려가면 다리를 접은 만큼 캡슐 아래를 줄인다
    (위 끝은 몸체에 대해 그대로). 질량·관성·구속 점은 그대로다."""
    T = TORSO; top = T['half_len'] + T['radius']; bottom = max(-top, depth - (T['z'] - SQUAT['gap']))
    if bottom <= -top: return [T['half_len'], T['radius']]
    return [(top - bottom) / 2 - T['radius'], T['radius'], (top + bottom) / 2]
CAMERA = dict(res=128, fov=1.2, period_ticks=16)
HUMAN = dict(res=256, eye_gap=0.064, fov=(2.0, 2.0, 0.3, 0.3), eye_y=(0.032, -0.032, 0.032, -0.032), fs=32000)   # 사람 사양(B BD2): 카메라 넷 = 왼·오른 넓은 시야, 왼·오른 오목(오목은 B가 128²로 줄인다), 두 귀 32 kHz
TOUCH_CELLS = 96
TOUCH_FINE = 384                                                    # 가는 칸(B 사람 사양, 코어가 늘 계산한다): 몸통·팔 거친 칸 48 × 6 + 손 48 × 2
FINE_STARTS = [6 * c for c in range(48)] + [288 + 2 * c for c in range(48)]   # 거친 칸 c의 첫 가는 칸(np.add.reduceat으로 묶는다)
FINE_TO_COARSE = [c for c in range(48) for _ in range(6)] + [48 + c for c in range(48) for _ in range(2)]
DELAY_TICKS = 20                                                   # 감각 → 명령 고정 지연 40 ms


def speed_limit(slope_tan=0.0, load_kg=0.0, run=True):
    """Tobler 꼴(최댓값으로 정규화) × 짐 계수."""
    tob = math.exp(-3.5 * abs(slope_tan + 0.05)) / math.exp(-3.5 * 0.05)
    return (RUN if run else WALK) * min(1.0, tob) * max(0.0, 1 - load_kg / LOAD_LIMIT)
