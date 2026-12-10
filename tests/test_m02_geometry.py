"""M02·A1: 질량·관성은 정확한 메시에서 계산해 Jolt에 덮어쓴다(12절 4). 형상 변경은 GeometryStore.edit 하나로: revision +1, 장부 이체,
Jolt 형상 교체, 충돌 형상 삼각형이 같은 revision으로 나온다(12절 3)."""
import time
import numpy as np
import pytest
from conftest import run
from origo.m_matter.geometry import mesh_mass_props, box_props, cut_convex
from origo.m_matter import materials


def jolt_vs_exact(w, obj):
    b = w.objects[obj]['body']; m, I, com = w.core.mass_props(b); s = w.core.spec(b)
    return m, I, s['mass'], np.array(s['inertia']).reshape(3, 3)


def test_mesh_mass_props_box_exact():
    from origo.w_world.world import box_mesh
    V, F = box_mesh([0.1, 0.2, 0.3]); m, com, I = mesh_mass_props(V, F, 2650.0); m2, _, I2 = box_props([0.1, 0.2, 0.3], 2650.0)
    assert abs(m - m2) <= 1e-12 * m2 and np.allclose(I, I2, rtol=1e-12, atol=1e-12 * np.abs(I2).max()) and np.allclose(com, 0, atol=1e-15)


@pytest.mark.parametrize('radius', [0.0, 0.001])
def test_override_mass_hull(small_world, radius):
    w = small_world; w.hull_radius = radius
    o = w.add_object('granite', 'hull', np.random.default_rng(5).normal(0, 0.03, (30, 3)), [1, 1, 0.3])
    mj, Ij, m, I = jolt_vs_exact(w, o)
    g = w.geom.get(o); me, _, Ie = mesh_mass_props(g['V'], g['F'], materials.get('granite')['density'])
    assert abs(mj - me) / me < 1e-6 and abs(m - me) / me < 1e-6          # 단정밀도 저장 한도
    assert np.allclose(Ij, Ie, rtol=1e-5, atol=1e-12)


def test_edit_cut_revision_ledger_jolt(small_world):
    w = small_world; w.ledger.open(('dust', 0))
    o = w.add_object('granite', 'hull', np.random.default_rng(6).normal(0, 0.04, (40, 3)), [1.5, 1.5, 0.3]); b = w.objects[o]['body']
    run(w, 30)
    g = w.geom.get(o); m0 = w.ledger[('object', o)]; total0 = w.ledger.total()
    V, F = cut_convex(g['V'], g['F'], [1, 0.3, 0.2], 0.0)
    rev = w.geom.edit(o, V, F, w.core, w.ledger, b, ('dust', 0))
    assert rev == 1 and w.core.spec(b)['rev'] == 1
    m1, _, I1 = mesh_mass_props(V, F, 2650.0)
    assert abs(w.ledger[('object', o)] - m1) <= 1e-12 * m0 and abs(w.ledger[('dust', 0)] - (m0 - m1)) <= 1e-12 * m0
    assert abs(w.ledger.total() - total0) <= 1e-12 * total0; w.ledger.check_closed()
    mj, Ij, _, _ = jolt_vs_exact(w, o); assert abs(mj - m1) / m1 < 1e-6
    T = w.core.triangles(b).reshape(-1, 3)                                # 보이는 것 = 부딪히는 것: 그 revision의 충돌 형상
    d = np.abs(T[:, None, :] - V[None]).max(2).min(1)
    assert d.max() < 1.01e-3                                              # Jolt 껍질 허용 오차 1 mm 안(J-7)
    P = np.zeros((1, 7), np.float32); R = np.zeros(1, np.uint32); A = np.zeros(1, np.uint8); w.core.poses_into(np.array([b], np.uint32), P, R, A)
    assert R[0] == 1
    run(w, 100, 0.3); w.check_state()


def test_edit_gripped_stone_keeps_grip(small_world):
    """쥔 물체의 형상을 바꿔도 구속·질량 덮어쓰기가 함께 동작한다(12절 4 '껍질·구속과 함께')."""
    w = small_world; w.ledger.open(('dust', 0)); run(w, 20)
    b = w.core.gripped(0, 1); o = w.body_obj[b]; g = w.geom.get(o)
    V, F = cut_convex(g['V'], g['F'], [1, 0, 0], 0.0)
    w.geom.edit(o, V, F, w.core, w.ledger, b, ('dust', 0))
    run(w, 200, 0.2)
    assert w.core.gripped(0, 1) == b and np.isfinite(w.core.poses64(np.array([b], np.uint32))).all()


def test_triangles_cost(small_world):
    w = small_world; bodies = [o['body'] for o in w.objects.values() if o['kind'] == 'hull']
    t = time.perf_counter(); n = 0
    for _ in range(50):
        for b in bodies: w.core.triangles(b); n += 1
    us = (time.perf_counter() - t) / n * 1e6
    print(f'triangles per hull body: {us:.1f} us')
    assert us < 100
