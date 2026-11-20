"""S02의 가장 작은 기하 모델(버리는 코드, 엔진과 무관). 타격 조건(점, 법선, 방향, 충격량)과 문턱 J_c로 절단면을 정해 볼록 몸돌을 자른다.
볼록체를 평면 하나로 자르면 두 조각 모두 볼록이라 볼록 분해가 필요 없다. 문턱·깊이 계수는 임시값(C 등급은 EXP01에서 문헌으로)."""
import numpy as np
import manifold3d as m3

J_C = 0.3            # N*s
D0, DK, DMAX = 0.004, 0.010, 0.030


def fracture_plane(p, n_in, d, J):
    """p: 타격점(세계), n_in: 몸돌 안쪽 단위 법선, d: 망치 속도 방향, J: 법선 충격량. 반환: (평면 법선 m, 평면 오프셋 c), 평면은 m.x = c, p 쪽이 m.x > c."""
    n_in = n_in / np.linalg.norm(n_in); d = d / np.linalg.norm(d)
    depth = min(DMAX, D0 + DK * (J / J_C - 1.0))
    dt = d - (d @ n_in) * n_in                       # 타격 방향의 접선 성분
    ang = np.arccos(np.clip(d @ n_in, -1, 1))        # 타격 각(0 = 법선 방향)
    if np.linalg.norm(dt) > 1e-9:
        dt = dt / np.linalg.norm(dt)
        m = -(np.cos(ang) * n_in + np.sin(ang) * dt)  # 바깥(p 쪽)을 향하는 법선
    else:
        m = -n_in
    m = m / np.linalg.norm(m)
    q = p + depth * n_in
    return m, float(m @ q), depth


def split(verts_world, p, n_in, d, J):
    """깨지지 않으면 None. 깨지면 (조각 꼭짓점, 몸돌 꼭짓점, 조각 부피, 몸돌 부피, 원래 부피, 평면 법선)."""
    if J < J_C: return None
    body = m3.Manifold.hull_points(np.asarray(verts_world, float))
    m, c, depth = fracture_plane(np.asarray(p, float), np.asarray(n_in, float), np.asarray(d, float), J)
    flake, core = body.split_by_plane(m.tolist(), c)       # split_by_plane: 첫째가 법선 쪽
    if flake.is_empty() or core.is_empty(): return None
    fv = flake.to_mesh64().vert_properties[:, :3]; cv = core.to_mesh64().vert_properties[:, :3]
    return fv, cv, flake.volume(), core.volume(), body.volume(), m


if __name__ == '__main__':
    # 자체 확인: 부피 보존과 조건 의존
    rng = np.random.default_rng(0); V = rng.normal(size=(40, 3)) * 0.025
    top = V[np.argmax(V[:, 2])]
    r1 = split(V, top, [0, 0, -1], [0, 0, -1], 0.6); r2 = split(V, top, [0, 0, -1], [np.sin(0.5), 0, -np.cos(0.5)], 0.6); r0 = split(V, top, [0, 0, -1], [0, 0, -1], 0.1)
    assert r0 is None and r1 is not None and r2 is not None
    assert abs((r1[2] + r1[3]) / r1[4] - 1) < 1e-12
    assert np.degrees(np.arccos(r1[5] @ r2[5])) > 5
    print('ok', r1[2], r2[2], np.degrees(np.arccos(r1[5] @ r2[5])))
