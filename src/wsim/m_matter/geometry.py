"""형상 저장소(M02)와 정확한 질량 성질. 형상을 바꾸는 길은 GeometryStore.edit 하나다(ARCHITECTURE 1절 revision 규칙)."""
import math
import numpy as np


def mesh_mass_props(V, F, rho):
    """닫힌 삼각형 메시(배정밀도)의 질량, 질량 중심, 질량 중심 기준 관성(3x3). 사면체 분해(원점 기준) 적분."""
    V = np.asarray(V, float); F = np.asarray(F, np.int64)
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    d = np.einsum('ij,ij->i', a, np.cross(b, c))            # 6 × 부호 있는 부피
    vol = d.sum() / 6.0
    com = (d[:, None] * (a + b + c)).sum(0) / (24.0 * vol)
    # 원점 기준 2차 모멘트 ∫ x_i x_j dV = Σ d/120 (Σ_v x_i x_j + (Σ_v x_i)(Σ_v x_j))
    s = a + b + c
    C = (np.einsum('n,ni,nj->ij', d, a, a) + np.einsum('n,ni,nj->ij', d, b, b) + np.einsum('n,ni,nj->ij', d, c, c) + np.einsum('n,ni,nj->ij', d, s, s)) / 120.0
    C = C * rho; m = rho * vol
    C -= m * np.outer(com, com)                              # 질량 중심으로 옮김
    I = np.trace(C) * np.eye(3) - C
    return m, com, I


def box_props(half, rho):
    hx, hy, hz = half; m = rho * 8 * hx * hy * hz
    return m, np.zeros(3), np.diag([m * (hy * hy + hz * hz) / 3, m * (hx * hx + hz * hz) / 3, m * (hx * hx + hy * hy) / 3])


def capsule_props(half_len, r, mass):
    """축 = z. 원기둥(길이 2h) + 반구 둘. 질량을 주고 관성을 돌려준다."""
    h = half_len; vc = math.pi * r * r * 2 * h; vs = 4 / 3 * math.pi * r ** 3; rho = mass / (vc + vs)
    mc, ms = rho * vc, rho * vs
    Izz = mc * r * r / 2 + ms * 2 * r * r / 5
    Ixx = mc * (r * r / 4 + (2 * h) ** 2 / 12) + ms * (2 * r * r / 5 + h * h + 3 * h * r / 8)
    return mass, np.zeros(3), np.diag([Ixx, Ixx, Izz])


def hull_mesh(points):
    import trimesh
    return trimesh.convex.convex_hull(np.asarray(points, float))


class GeometryStore:
    """물체 → (revision, 단일 재료 부품의 정확한 메시). 소비자는 (물체, revision)으로 읽는다."""

    def __init__(self):
        self.parts = {}      # 물체 id -> dict(material, V, F, rev)

    def add(self, obj, material, V, F):
        self.parts[obj] = dict(material=material, V=np.asarray(V, float), F=np.asarray(F, np.int64), rev=0)

    def get(self, obj):
        return self.parts[obj]

    def edit(self, obj, V, F, world, ledger, body, debit_to):
        """형상 변경 한 번: revision +1, 질량 차이는 장부 이체(debit_to 계정으로), Jolt 형상 교체와 질량·관성 덮어쓰기. 끝나기 전에는 스텝을 진행하지 않는다."""
        from . import materials
        p = self.parts[obj]; rho = materials.get(p['material'])['density']
        m0, _, _ = mesh_mass_props(p['V'], p['F'], rho)
        m1, com, I = mesh_mass_props(V, F, rho)
        if not (m1 > 0 and m1 <= m0 * (1 + 1e-12)):
            raise ValueError('edit must remove material (new mass must be > 0 and <= old)')
        ledger.transfer(('object', obj), debit_to, m0 - m1)
        world.set_shape(body, np.concatenate([[0.0], np.asarray(V, np.float32).ravel()]).astype(np.float32), float(m1), I.astype(np.float32))
        p.update(V=np.asarray(V, float), F=np.asarray(F, np.int64), rev=p['rev'] + 1); p.pop('E', None)   # 모서리 캐시는 그 revision의 것
        return p['rev']


def cut_convex(V, F, n, d):
    """볼록 메시를 평면 n·x = d로 자르고 n·x <= d 쪽을 돌려준다(배정밀도). 볼록체를 평면으로 자르면 조각도 볼록이다(ARCHITECTURE 3.2절)."""
    V = np.asarray(V, float); n = np.asarray(n, float); s = V @ n - d
    E = np.unique(np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1), axis=0)
    a, b = s[E[:, 0]], s[E[:, 1]]; x = (a < 0) != (b < 0)
    t = (a[x] / (a[x] - b[x]))[:, None]
    P = np.concatenate([V[s <= 0], V[E[x, 0]] + t * (V[E[x, 1]] - V[E[x, 0]])])
    h = hull_mesh(P)
    return h.vertices, h.faces
