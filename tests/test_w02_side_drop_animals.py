"""사람이 떠난 곁 창은 산 동물이 있어도 닫힌다(A163, human-mind 후속 12). 기준은 돌리기 전에 적었다:
- 두 사람이 원점 청크에서 출발해 한 명(a)은 동쪽 청크 (1, 0)로 70 m 걸어가 곁 창이 열린다. 그 곁 창에 산 토끼를 둔다(늘 깨어 있다).
- a가 원점으로 돌아오면 곁 창이 닫히고(len(w.side) == 0) 토끼는 얼려진다(몸체 없음, 얼린 기록 있음, 살아 있음). 장부·청크·보관 배열이 닫힌다.
  고치기 전에는 산 동물이 깨어 있어 곁 창이 영원히 남았다.
- a가 다시 동쪽으로 가면 곁 창이 다시 열리고 토끼가 같은 자세로 되살아나 산 채로 서 있다."""
import numpy as np
from origo.w_world.world import World
from origo.i_interface.puppet import Puppet, run


def test_side_window_closes_with_live_animal():
    w = World(seed=0, threads=2)
    ka, kb = w.add_agent(1.0, 0.0, 0.0), w.add_agent(-1.0, 0.0, np.pi); pa, pb = Puppet(w, ka), Puppet(w, kb)
    run(w, [pa, pb], pa.wait(1.0))
    for x in (35.0, 70.0): run(w, [pa, pb], pa.walk_to(x, 0.0, 0.0, vmax=1.4, tol=0.05))
    assert list(w.side) == [(1, 0)] and w.detail_chunk == (0, 0), (w.detail_chunk, list(w.side))
    p = np.array([150.0, 5.0]); hare = w.animals.add('hare', [*p, w.ground(*p)])
    run(w, [pa, pb], pa.wait(1.0)); assert w.core.is_active(w.objects[hare]['body'])
    for x in (35.0, 2.0): run(w, [pa, pb], pa.walk_to(x, 0.0, np.pi, vmax=1.4, tol=0.05))
    run(w, [pa, pb], pa.wait(0.2))
    assert len(w.side) == 0, list(w.side)
    assert w.objects[hare]['body'] is None and hare in w.frozen and w.animals.a[hare]['alive']
    X0 = w.frozen[hare]['pose'].copy()
    w.ledger.check_closed(); w.chunks.check(); w._check_dormant()
    for x in (35.0, 70.0): run(w, [pa, pb], pa.walk_to(x, 0.0, 0.0, vmax=1.4, tol=0.05))
    b = w.objects[hare]['body']
    assert list(w.side) == [(1, 0)] and b is not None and w.animals.a[hare]['alive']
    assert np.allclose(w.core.poses64(np.array([b], np.uint32))[0][:3], X0[:3], atol=0.5)   # 되살린 뒤 몇 틱 움직였을 수 있다
