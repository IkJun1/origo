"""볼록 형상의 평면 단면(S02 균열 면적, S04 날 접촉 면적). 볼록체의 단면은 볼록 다각형이다."""
import numpy as np
from scipy.spatial import ConvexHull, QhullError


def basis(m):
    m = np.asarray(m, float); a = np.eye(3)[np.argmin(np.abs(m))]
    u = np.cross(m, a); u /= np.linalg.norm(u)
    return u, np.cross(m, u)


def edges(F):
    F = np.asarray(F)
    return np.unique(np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1), axis=0)


def plane_points(V, E, m, c):
    """볼록 메시 모서리와 평면 m·x = c의 교점."""
    s = V @ m - c; a, b = s[E[:, 0]], s[E[:, 1]]; x = (a < 0) != (b < 0)
    t = (a[x] / (a[x] - b[x]))[:, None]
    return V[E[x, 0]] + t * (V[E[x, 1]] - V[E[x, 0]])


def section(V, E, m, c):
    """단면 넓이(m2), 2D 점(u, v 좌표), u, v."""
    P = plane_points(V, E, m, c); u, v = basis(m)
    if len(P) < 3: return 0.0, np.zeros((0, 2)), u, v
    Q = np.stack([P @ u, P @ v], 1)
    try: return float(ConvexHull(Q).volume), Q, u, v          # 2D에서 volume = 넓이
    except QhullError: return 0.0, Q, u, v                      # 한 점이나 선분(넓이 0)


def max_dim(V):
    V = np.asarray(V, float)
    return float(np.sqrt(((V[:, None, :] - V[None]) ** 2).sum(-1).max())) if len(V) > 1 else 0.0


def surface_along(V, F, p, d):
    """점 p를 지나는 직선 p + s·d가 볼록 메시에 들어가는 점(d 방향으로 들어감). p가 안에 있으면 뒤로 물러나 표면에 둔다.
    직선이 비켜 가면 p에 가장 가까운 꼭짓점."""
    V = np.asarray(V, float); F = np.asarray(F)
    n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]); n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-300
    off = np.einsum('ij,ij->i', n, V[F[:, 0]]); nd = n @ d; t = (off - n @ p) / np.where(nd == 0, 1e-300, nd)
    enter = t[nd < 0].max() if (nd < 0).any() else -np.inf; leave = t[nd > 0].min() if (nd > 0).any() else np.inf
    if enter <= leave and np.isfinite(enter): return p + enter * d
    return V[np.argmin(((V - p) ** 2).sum(1))]


def min_thickness(V):
    """가장 얇은 방향의 두께(주축 셋 가운데 가장 짧은 폭)."""
    V = np.asarray(V, float); X = V - V.mean(0)
    _, vec = np.linalg.eigh(X.T @ X)
    return float(np.ptp(X @ vec[:, 0]))
