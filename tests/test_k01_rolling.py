"""K01·D8: 구름 저항(3.6절). 2단계 K1 장면처럼 지형 위 물체(공·돌·막대·상자)를 재운 뒤 0.2 m/s로 한 번 쳐서,
2초 안에 다시 잠들고 그 뒤 이동 ≤ 1e-5 m/s, 근거 없는 에너지 증가 ≤ 0.1%/s(D 기준)인지 본다(12절 6)."""
import numpy as np
import pytest
from origo.w_world.world import World
from origo.w_world.clock import DT
from origo.m_matter.geometry import capsule_props
from origo.w_world import terrain


def k1_scene():
    w = World(seed=0, threads=8); rng = np.random.default_rng(3); objs = []
    def spot(flat):
        while True:
            x, y = rng.uniform(-30, 30, 2); r = np.hypot(x, y)
            if (r < terrain.CAMP_R - 1) if flat else (terrain.CAMP_R + 4 < r < 30): return x, y
    def z(x, y, h): return terrain.height_at(w.H, x, y) + h + 0.01
    for flat, kinds in ((True, dict(sphere=50, hull=50, capsule=30, box=50)), (False, dict(hull=50, box=50))):
        for kind, n in kinds.items():
            for _ in range(n):
                x, y = spot(flat)
                if kind == 'sphere': r = rng.uniform(0.03, 0.1); objs.append(w.add_object('granite', 'sphere', r, [x, y, z(x, y, r)]))
                elif kind == 'hull': s = rng.uniform(0.01, 0.03); objs.append(w.add_object('granite', 'hull', rng.normal(0, s, (24, 3)), [x, y, z(x, y, 3 * s)]))
                elif kind == 'capsule':
                    h, r = rng.uniform(0.2, 0.5), rng.uniform(0.01, 0.025)
                    objs.append(w.add_object('wood', 'capsule', [h, r], [x, y, z(x, y, r)], q=[0.7071068, 0.7071068, 0, 0]))
                else: a = rng.uniform(0.04, 0.1); objs.append(w.add_object('granite', 'box', [a, a * 0.8, a * 0.6], [x, y, z(x, y, a * 0.6)]))
    return w, objs


def mech_energy(w, bodies, z0):
    X = w.core.poses64(np.array(bodies, np.uint32)); E = 0.0
    for i, b in enumerate(bodies):
        s = w.core.spec(b); m = s['mass']; I = np.array(s['inertia']).reshape(3, 3); q = X[i, 3:7]; v = X[i, 7:10]; om = X[i, 10:13]
        wq, xq, yq, zq = q; R = np.array([[1 - 2 * (yq * yq + zq * zq), 2 * (xq * yq - wq * zq), 2 * (xq * zq + wq * yq)], [2 * (xq * yq + wq * zq), 1 - 2 * (xq * xq + zq * zq), 2 * (yq * zq - wq * xq)], [2 * (xq * zq - wq * yq), 2 * (yq * zq + wq * xq), 1 - 2 * (xq * xq + yq * yq)]])
        E += 0.5 * m * v @ v + 0.5 * om @ (R @ I @ R.T) @ om + m * 9.81 * (X[i, 2] - z0[i])
    return E


def test_k1_resleep_with_rolling_resistance():
    w, objs = k1_scene(); bodies = [w.objects[o]['body'] for o in objs]
    for _ in range(300): w.control_tick()                               # 3초: 내려앉아 잠든다
    assert sum(w.core.is_active(b) for b in bodies) == 0
    z0 = w.core.poses64(np.array(bodies, np.uint32))[:, 2].copy()
    rng = np.random.default_rng(4)
    for b in bodies:
        a = rng.uniform(0, 2 * np.pi); w.core.add_velocity(b, np.array([0.2 * np.cos(a), 0.2 * np.sin(a), 0], np.float32))
    E0 = mech_energy(w, bodies, z0); Emax = E0; asleep_at = {}
    for c in range(250):                                                # 2.5초
        w.control_tick()
        if c % 5 == 4: Emax = max(Emax, mech_energy(w, bodies, z0))
        for b in bodies:
            if b not in asleep_at and not w.core.is_active(b): asleep_at[b] = (c + 1) * 5 * DT
    late = [w.core.spec(b)['kind'] for b in bodies if asleep_at.get(b, 9) > 2.0]
    t = sorted(asleep_at.values())
    print(f'다시 잠듦: {len(asleep_at)}/{len(bodies)}, 최대 {max(t):.2f} s, 2초 넘김 종류 {late}; E0 {E0:.4f} J, 최대 {Emax:.4f} J')
    assert not late
    assert Emax <= E0 * (1 + 0.001 * 2.5) + 1e-9
    X0 = w.core.poses64(np.array(bodies, np.uint32))
    for _ in range(50): w.control_tick()
    X1 = w.core.poses64(np.array(bodies, np.uint32))
    assert np.abs(X1[:, :3] - X0[:, :3]).max() / 0.5 <= 1e-5          # 잠든 뒤 이동


def test_rolling_ball_stops_by_coefficient():
    """평지에서 굴린 공이 μ_r에 맞게 멈춘다: 구름(미끄럼 없음) 공의 감속은 (5/7)·μ_r·g. P 위치 10%(K01)."""
    from origo.k_mech import agents as ka
    from origo import _core
    c = _core.World(DT, 1, 64); mu_r = 0.04
    c.add_body(ka.BOX, np.array([20, 20, 0.5, 0], np.float32), np.array([0, 0, -0.5]), np.array([1, 0, 0, 0], np.float32), ka.STATIC, ka.L_STATIC, 0.8, 0, mu_r, 0, np.zeros(9, np.float32), False, False, -1, False)
    r = 0.05; m = 2650 * 4 / 3 * np.pi * r ** 3
    b = c.add_body(ka.SPHERE, np.array([r], np.float32), np.array([0, 0, r]), np.array([1, 0, 0, 0], np.float32), ka.DYNAMIC, ka.L_MOVING, 0.8, 0, mu_r, m, (np.eye(3) * 0.4 * m * r * r).astype(np.float32), False, False, -1, True)
    v0, mu = 0.5, 0.8; c.add_velocity(b, np.array([v0, 0, 0], np.float32))      # 회전 없이 미끄러지며 출발한다
    for _ in range(3000):
        c.advance(5)
        if c.poses64(np.array([b], np.uint32))[0, 7] < 1e-4: break
    d = c.poses64(np.array([b], np.uint32))[0, 0]
    a = 5 / 7 * mu_r * 9.81; v1 = 5 / 7 * v0                         # 마찰로 구름이 되면 5/7 v0, 그 뒤 감속 a
    ref = (v0 ** 2 - v1 ** 2) / (2 * mu * 9.81) + v1 ** 2 / (2 * a)
    print(f'구른 거리 {d:.4f} m, 기준 {ref:.4f} m')
    assert abs(d - ref) <= 0.1 * ref
