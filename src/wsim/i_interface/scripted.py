"""스크립트 제어기(B 대신, 7.1절 끝): B 명령만 쓴다(몸통 속도, 손 임피던스 목표, 쥐기). 정답(물체 ID·전역 좌표)을 쓰지 않는다."""
import numpy as np

READY = [np.array([0.30, 0.25, 0.0]), np.array([0.30, -0.25, 0.0])]   # 몸통 기준(x 앞, y 왼쪽, z 위; 원점 = 몸통 중심)
UP, DOWN = np.array([0.30, -0.22, 0.25]), np.array([0.45, -0.22, -0.40])
PERIOD, T_UP, T_HIT = 2.0, 1.2, 0.20                                  # 휘두르기 주기, 들기 끝, 내려치기 시간(약 3.3 m/s)
GRIP, RELEASE, KEEP = 1, 2, 0


def minjerk(a, b, s, T):
    """최소 저크 보간 위치와 속도(s ∈ [0, 1], 구간 시간 T)."""
    s = min(max(s, 0.0), 1.0); p = 10 * s ** 3 - 15 * s ** 4 + 6 * s ** 5; dp = (30 * s ** 2 - 60 * s ** 3 + 30 * s ** 4) / T
    return a + (b - a) * p, (b - a) * dp


def command(k, t):
    """개체 k의 시각 t 명령 한 행(31)과 쥐기 명령(왼손, 오른손). L1 걷기 + L2 휘두르기(오른손)."""
    row = np.zeros(31, np.float32)
    row[0:3] = [0.5, 0.0, 0.15 * (1 if k % 2 else -1)]                   # 앞으로 0.5 m/s, 천천히 돈다
    ph = (t + 0.25 * k) % PERIOD
    if ph < T_UP: x, v = minjerk(READY[1], UP, ph / T_UP, T_UP)
    elif ph < T_UP + T_HIT: x, v = minjerk(UP, DOWN, (ph - T_UP) / T_HIT, T_HIT)
    else: x, v = minjerk(DOWN, READY[1], (ph - T_UP - T_HIT) / (PERIOD - T_UP - T_HIT), PERIOD - T_UP - T_HIT)
    row[3:6] = READY[0]; row[6:9] = x
    row[9:17] = [1, 0, 0, 0, 1, 0, 0, 0]
    row[20:23] = v; row[23:25] = 1.0
    return row, (KEEP, GRIP if t < 0.1 else KEEP)
