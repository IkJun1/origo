"""걸어서 청크 넘기(청크 스트리밍, W02·W04, A79). 기준은 돌리기 전에 적었다(장부 A, 재현 비트 동일):
- 개체가 x = 50 m(청크 (0, 0))에서 x = 80 m(청크 (1, 0))까지 걸으면 창이 (1, 0)으로 옮겨 간다(한 번). 걷는 내내 몸통이 발밑 땅 + 0.9 m에서 1 cm 안이다.
- 앞 창에 두고 온 잠든 돌은 기록으로 얼고, 되돌아 걸어오면(x = 50 m) 같은 자세로 되살아난다.
- 매번 장부·흙·물·공기·청크 배열이 닫힌다. 옮긴 뒤 저장 → 복원 → 계속이 비트 동일하다."""
import numpy as np
from origo.w_world.world import World
from origo.i_interface.puppet import Puppet, run


def test_walk_across_chunk_border_and_back():
    w = World(seed=0, threads=2)
    st = w.add_object('granite', 'box', [0.05, 0.05, 0.05], [45.0, 3.0, w.ground(45.0, 3.0) + 0.06])
    k = w.add_agent(50.0, 0.0, 0.0); p = Puppet(w, k); errs = []; chunks = []
    for _ in range(200): w.control_tick(np.stack([p.apply()]))
    X0 = w.core.poses64(np.array([w.objects[st]['body']], np.uint32))[0][:7].copy()
    def walk(x):
        for i, _ in enumerate(p.walk_to(x, 0.0, 0.0 if x > 60 else np.pi, vmax=1.4, tol=0.05)):
            if i % 10 == 0:
                c = p.torso()[0]; errs.append(abs(c[2] - (w.ground(c[0], c[1]) + 0.9))); chunks.append(w.detail_chunk)
            yield
    run(w, [p], walk(80.0))
    assert w.detail_chunk == (1, 0) and w.objects[st]['body'] is None and max(errs) < 0.01, (w.detail_chunk, max(errs))
    w.ledger.check_closed(); w.water.check(); w.air.check(); w.chunks.check()
    blob = w.save(); run(w, [p], p.wait(0.5)); a = w.state_hash()
    w2 = World.restore(blob, 2); p2 = Puppet(w2, k); p2.row = p.row.copy(); run(w2, [p2], p2.wait(0.5)); assert w2.state_hash() == a
    run(w, [p], walk(50.0))
    assert w.detail_chunk == (0, 0) and w.objects[st]['body'] is not None and max(errs) < 0.01
    assert np.array_equal(w.core.poses64(np.array([w.objects[st]['body']], np.uint32))[0][:7], X0)
    assert sum(1 for a, b in zip(chunks, chunks[1:]) if a != b) == 2                 # 넘을 때마다 한 번씩
    w.ledger.check_closed(); w.water.check(); w.air.check(); w.chunks.check()
