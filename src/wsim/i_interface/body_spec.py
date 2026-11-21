"""개체 몸 사양 잠정값(ARCHITECTURE 7.3절, 사람 기준. 사전 지식, 미검증. B 설계 때 확정)."""
import math

TORSO = dict(radius=0.18, half_len=0.5, z=0.9, mass=52.0)          # 몸통 캡슐: 중심 0.9 m, 위 1.58 m
SHOULDER = dict(y=0.22, z=1.35)                                     # 어깨 높이 1.35 m
UPPER = dict(radius=0.04, length=0.30, mass=2.0)
FORE = dict(radius=0.035, length=0.27, mass=1.5)
HAND = dict(half=(0.05, 0.025, 0.08), mass=0.5)                    # 손가락 없는 상자. 로컬 z = 팔 방향, 손바닥 = −z 면
EYE_Z, EAR_GAP = 1.55, 0.18
DRIVE = dict(K=3000.0, D=2 * math.sqrt(3000.0 * 1.0), Fmax=300.0, Pmax=500.0, Kr=60.0, Tmax=30.0,
             grip_F=300.0, grip_T=15.0, grip_reach=0.005, torso_force=800.0, grip_window=0.030, grip_mu=0.8, held_I=1e-4, palm_z=-0.08)
WALK, RUN, LOAD_LIMIT = 1.4, 5.0, 40.0
CAMERA = dict(res=128, fov=1.2, period_ticks=16)
TOUCH_CELLS = 96
DELAY_TICKS = 20                                                   # 감각 → 명령 고정 지연 40 ms


def speed_limit(slope_tan=0.0, load_kg=0.0, run=True):
    """Tobler 꼴(최댓값으로 정규화) × 짐 계수."""
    tob = math.exp(-3.5 * abs(slope_tan + 0.05)) / math.exp(-3.5 * 0.05)
    return (RUN if run else WALK) * min(1.0, tob) * max(0.0, 1 - load_kg / LOAD_LIMIT)
