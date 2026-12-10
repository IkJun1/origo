"""곁 창의 고인 물(A94, A84 보충). 기준은 돌리기 전에 적었다(장부 A, F02 잠긴 깊이 15%):
- 곁 창(청크 (1, 0))의 못(바닥을 0.5 m 판 4 × 4 m, 물 0.3 m)에 나무 상자(두께 0.2 m, 밀도 600)를 놓으면 뜬다: 3초 뒤 잠긴 깊이 = 두께 × 0.6 ±15%.
  같은 곳의 화강암 상자는 바닥에 닿는다(2 cm 안).
- 곁 창 물이 흐른다: 못 둘레 마른 땅 칸에 부은 물 200 kg이 5초 뒤 9칸 넘게 퍼진다. 장부·보관 물 배열 닫힘.
- 수면이 그려진다: 첫 창 물 메시에 곁 창 못 칸의 삼각형이 들어 있다.
- 저장 → 복원 → 계속이 비트 동일하다."""
import numpy as np
from origo.w_world.world import World
from test_f01_f02_water import run


def side_pond():
    w = World(seed=0, threads=2); w._add_side((1, 0)); sd = w.side[(1, 0)]; org = sd['origin']
    n = sd['H'].shape[0]; cell = 128.0 / (n - 1); c = np.array([20.0, 10.0])               # 못 가운데(곁 창 좌표)
    i0, j0 = int(round((c[0] - 2 + 64) / cell)), int(round((c[1] - 2 + 64) / cell))
    req = np.asarray(w.core.spec(sd['body'])['p'][2:2 + n * n], np.float32).reshape(n, n)
    bed = float(req[j0:j0 + 9, i0:i0 + 9].min()) - 0.5
    w.edit_terrain(sd['body'], j0, i0, np.full((9, 9), bed, np.float32))
    wat = w.side_waters()[0]; m = np.zeros_like(wat.surf.h, bool); jj, ii = wat.surf.ij(org[0] + c[0], org[1] + c[1])
    m[jj - 1:jj + 2, ii - 1:ii + 2] = True; wat.fill(bed + 0.3, mask=m)
    return w, wat, org + c, bed


def test_side_window_pond_floats_wood_and_sinks_stone():
    w, wat, p, bed = side_pond()
    wood = w.add_object('wood', 'box', [0.15, 0.15, 0.1], [p[0] - 0.3, p[1], bed + 0.45])
    rock = w.add_object('granite', 'box', [0.05] * 3, [p[0] + 0.4, p[1], bed + 0.4])
    run(w, 3.0)
    eta = wat.surf.surface(np.array([p[0]]), np.array([p[1]]))[0][0]
    V, _ = w.mesh_world(wood); draft = eta - V[:, 2].min()
    assert abs(draft / (0.2 * 0.6) - 1) <= 0.15, (draft, eta)
    V, _ = w.mesh_world(rock); assert abs(V[:, 2].min() - bed) <= 0.02, V[:, 2].min()
    assert any(abs(t[2] - eta) < 0.01 for t in w.water.mesh(force=True).reshape(-1, 3))
    w.ledger.check_closed(); w.water.check(); w._check_dormant()
    blob = w.save(); run(w, 0.5); a = w.state_hash(); w2 = World.restore(blob, 2); run(w2, 0.5); assert w2.state_hash() == a


def test_side_window_water_spreads():
    w, wat, p, bed = side_pond(); s = wat.surf
    q = p + [-10.0, 0.0]; s.add(q[0], q[1], 200.0, ('external', 'world')); m0 = s.mass()
    J0 = (s.h > 1e-4).sum(); run(w, 5.0)
    assert (s.h > 1e-4).sum() >= J0 + 9, ((s.h > 1e-4).sum(), J0)
    w.ledger.check_closed(); w.water.check(); w._check_dormant()


def test_side_window_streams_run():
    """A102: 물길이 지나는 청크를 곁 창으로 열면 그 창 물에 샘이 생기고 10초 뒤 그 창 지표수가 0보다 많다(전에는 첫 창만 샘을 가졌다). 장부 닫힘."""
    from origo.w_world.nature import stream_segments
    from origo.w_world.chunks import N, HALF as CH
    w = World(seed=0, threads=2, nature=True); me = lambda c: (c[1] + CH) * N + (c[0] + CH)
    segs = stream_segments(0); near = [(i, j) for i in range(-3, 4) for j in range(-3, 4) if (i, j) != (0, 0) and abs(i) + abs(j) <= 3]
    c = next(c for c in near if any(s['src'] == me(c) or s['dst'] == me(c) for s in segs))
    w._add_side(c); wat = w.dormant[w.side[c]['home']]['water']
    assert wat.springs, c
    for _ in range(1000): w.control_tick()
    assert wat.surf.mass() > 0
    w.ledger.check_closed()
