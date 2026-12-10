"""흩어진 개체(청크 스트리밍, W02·W04·P04, A84). 기준은 돌리기 전에 적었다(장부 A, 재현 비트 동일):
- 두 개체가 원점 청크에서 출발해 한 명은 동쪽 청크 (1, 0), 한 명은 서쪽 청크 (−1, 0)로 걸어간다(각 70 m). 둘 다 걷는 내내 몸통이 발밑 땅 + 0.9 m에서 1 cm 안이다.
- 끝에서 두 개체가 든 청크마다 창(첫 창 하나 + 곁 창 하나)이 있고, 개체가 없는 원점 청크는 거둔다(그곳의 잠든 돌은 얼린다).
- 곁 창에서 놓은 돌이 그 땅 위에 멈춘다(관통 ≤ 1 mm + 쌍선형 근사 2 mm). 장부·흙·물·공기·청크·보관 배열이 닫힌다.
- 곁 창이 있는 세계의 저장 → 복원 → 계속이 비트 동일하다. 둘이 다시 원점으로 모이면 창이 하나로 돌아오고 얼었던 돌이 같은 자세로 되살아난다."""
import numpy as np
from origo.w_world.world import World
from origo.i_interface.puppet import Puppet, run


def test_two_agents_scatter_and_regroup():
    w = World(seed=0, threads=2)
    st = w.add_object('granite', 'box', [0.05, 0.05, 0.05], [3.0, 3.0, 0.06])
    ka, kb = w.add_agent(1.0, 0.0, 0.0), w.add_agent(-1.0, 0.0, np.pi); pa, pb = Puppet(w, ka), Puppet(w, kb); errs = []
    run(w, [pa, pb], pa.wait(2.0)); X0 = w.core.poses64(np.array([w.objects[st]['body']], np.uint32))[0][:7].copy()
    def both(xa, xb):
        ga, gb = pa.walk_to(xa, 0.0, 0.0 if xa > 0 else np.pi, vmax=1.4, tol=0.05), pb.walk_to(xb, 0.0, np.pi if xb < 0 else 0.0, vmax=1.4, tol=0.05)
        done = [False, False]
        for i in range(4000):
            for n, g in enumerate((ga, gb)):
                if not done[n]:
                    try: next(g)
                    except StopIteration: done[n] = True
            if i % 20 == 0:
                for p in (pa, pb):
                    c = p.torso()[0]; errs.append(abs(c[2] - (w.ground(c[0], c[1]) + 0.9)))
            yield
            if all(done): return
    for xa, xb in ((35.0, -35.0), (70.0, -70.0)): run(w, [pa, pb], both(xa, xb))
    chunks = {w.detail_chunk, *w.side}
    assert chunks == {(1, 0), (-1, 0)} and len(w.side) == 1 and w.objects[st]['body'] is None, (w.detail_chunk, list(w.side))
    assert max(errs) < 0.01, max(errs)
    side = next(iter(w.side.values()))['origin']; x = side + [4.0, 2.0]
    rk = w.add_object('granite', 'box', [0.05, 0.05, 0.05], [x[0], x[1], w.ground(*x) + 0.3])
    run(w, [pa, pb], pa.wait(2.0))
    V, _ = w.mesh_world(rk); lo = V[np.argmin(V[:, 2])]; assert lo[2] - w.ground(lo[0], lo[1]) > -3e-3
    w.ledger.check_closed(); w.water.check(); w.air.check(); w.chunks.check(); w._check_dormant()
    blob = w.save(); run(w, [pa, pb], pa.wait(0.5)); h = w.state_hash()
    w2 = World.restore(blob, 2); qa, qb = Puppet(w2, ka), Puppet(w2, kb); qa.row = pa.row.copy(); qb.row = pb.row.copy()
    run(w2, [qa, qb], qa.wait(0.5)); assert w2.state_hash() == h
    for xa, xb in ((35.0, -35.0), (2.0, -2.0)): run(w, [pa, pb], both(xa, xb))
    assert w.detail_chunk == (0, 0) and not w.side and w.objects[st]['body'] is not None
    assert np.array_equal(w.core.poses64(np.array([w.objects[st]['body']], np.uint32))[0][:7], X0) and max(errs) < 0.01
    w.ledger.check_closed(); w.water.check(); w.chunks.check(); w._check_dormant()
