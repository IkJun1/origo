"""지형(W01): 시드로 정한 높이장. 충돌·시각·수문은 모두 Jolt가 양자화한 표본(heights)을 읽는다(같은 값)."""
import numpy as np

N, HALF = 257, 64.0          # 128 m 청크 하나, 0.5 m 격자
CAMP_R = 12.0                # 야영지 반경: 평평


def generate(seed=0, n=N, half=HALF, center=(0.0, 0.0), streams=None, relief=False):
    """같은 시드 → 비트 동일한 높이(행 = y, 열 = x). center: 상세 창 가운데(세계 좌표, 청크 가운데). 반환 xs는 창 기준 좌표.
    높이 = 잔굴곡(±0.4 m, 원점 야영지 반경 12 m는 평평) + 8 km 큰 규모 지형(청크 가운데 높이의 쌍선형, 원점 청크 안은 0으로 줄인다).
    한 함수를 세계 좌표로 읽어서 이웃 창의 경계 높이가 같다(A75). 원점 창은 지난 지형과 비트 같다."""
    rng = np.random.default_rng(seed)
    k = rng.uniform(0.8, 1.25, 4); ph = rng.uniform(0, 2 * np.pi, 2)
    xs = np.linspace(-half, half, n); X, Y = np.meshgrid(xs + center[0], xs + center[1])
    f = 0.3 * np.sin(X / (7.0 * k[0]) + ph[0]) * np.cos(Y / (9.0 * k[1])) + 0.1 * np.sin(X / (2.3 * k[2]) + Y / (3.1 * k[3]) + ph[1])
    w = np.clip((np.hypot(X, Y) - CAMP_R) / 4.0, 0.0, 1.0)
    H = f * w + coarse(seed, X, Y, relief)
    if streams: H = carve(H, X, Y, streams, center, half)
    return xs, H.astype(np.float32)


def carve(H, X, Y, streams, center, half):
    """물길(A96, 자연 세계만): 물길 꺾은선까지 거리 d < 1.5 hw인 표본을 바닥 높이(양 끝 큰 규모 높이의 선형 보간 − 깊이 D) + D (d / hw)²로 판다(낮출 때만).
    야영지(반경 CAMP_R + 5 m)는 파지 않는다."""
    lo, hi = np.asarray(center) - half - 10.0, np.asarray(center) + half + 10.0
    for s in streams:
        P = s['P']
        if (P[:, 0].max() < lo[0]) or (P[:, 0].min() > hi[0]) or (P[:, 1].max() < lo[1]) or (P[:, 1].min() > hi[1]): continue
        A, B = P[:-1], P[1:]; AB = B - A; L2 = np.maximum((AB ** 2).sum(1), 1e-12)
        dmin = np.full(X.shape, np.inf); u = np.zeros(X.shape); m = len(A)
        for k in range(m):
            t = np.clip(((X - A[k, 0]) * AB[k, 0] + (Y - A[k, 1]) * AB[k, 1]) / L2[k], 0.0, 1.0)
            d = np.hypot(X - A[k, 0] - t * AB[k, 0], Y - A[k, 1] - t * AB[k, 1]); better = d < dmin
            dmin = np.where(better, d, dmin); u = np.where(better, (k + t) / m, u)
        bed = s['z0'] + (s['z1'] - s['z0']) * u - s['D']; prof = bed + s['D'] * (dmin / s['hw']) ** 2
        cut = (dmin < 1.5 * s['hw']) & (np.hypot(X, Y) > CAMP_R + 5.0)
        H = np.where(cut, np.minimum(H, prof), H)
    return H


def coarse(seed, X, Y, relief=False):
    """8 km 큰 규모 높이(청크 가운데 값의 쌍선형). 원점 청크(|x|, |y| ≤ 64 m)에서 0, 바깥 128 m에 걸쳐 smoothstep으로 1까지."""
    from .chunks import elevation, SIZE, HALF as CH, N as CN
    z = elevation(seed, relief); u = np.clip(X / SIZE + CH, 0, CN - 1); v = np.clip(Y / SIZE + CH, 0, CN - 1)
    i = np.minimum(np.floor(u).astype(int), CN - 2); j = np.minimum(np.floor(v).astype(int), CN - 2); a = u - i; b = v - j
    zi = (1 - a) * (1 - b) * z[j, i] + a * (1 - b) * z[j, i + 1] + (1 - a) * b * z[j + 1, i] + a * b * z[j + 1, i + 1]
    t = np.clip((np.maximum(np.abs(X), np.abs(Y)) - 64.0) / 128.0, 0, 1); t = t * t * (3 - 2 * t)
    return zi * t


def height_at(H, x, y, n=N, half=HALF):
    """양자화된 표본 H에서 쌍선형 보간 높이(Jolt 삼각형과는 칸 대각선 방향에서 다를 수 있다: 근사)."""
    cell = 2 * half / (n - 1); u = (x + half) / cell; v = (y + half) / cell
    i = int(np.clip(np.floor(u), 0, n - 2)); j = int(np.clip(np.floor(v), 0, n - 2)); a = u - i; b = v - j
    return float((1 - a) * (1 - b) * H[j, i] + a * (1 - b) * H[j, i + 1] + (1 - a) * b * H[j + 1, i] + a * b * H[j + 1, i + 1])
