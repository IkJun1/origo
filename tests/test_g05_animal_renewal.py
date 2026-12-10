"""G05 동물 개체 수 회복(A139). 기준은 돌리기 전에 적었다(값은 nature.GROWTH):
- 구역(청크)마다 종별 개체 수 N = 산 마릿수 + 쌓인 몫 f가 로지스틱 dN/dt = r · max(N, 1) · (1 − N/K)로 늘고(K = 처음 놓은 마릿수, max(N, 1)은 둘레에서 들어오는 몫),
  산 마릿수가 N을 반올림한 수보다 적으면 다 자란 한 마리가 나타난다.
- 원점 청크의 산토끼(K = 3, r = 0.34/년)를 모두 죽이고 한 달마다 부르면: 첫 마리는 2.21년(N이 0.5에 닿을 때, 그 전 N < 1은 직선 0.227/년),
  둘째는 6.45년, 셋째는 11.18년(각 ±1달)에 나타나고 K를 넘지 않는다. 사슴은 이 청크에 처음부터 없어(K = 0) 생기지 않는다.
  (처음 판은 원점 청크에 사슴 3마리를 가정했는데, 원점 청크에는 사슴이 없고 산토끼 3마리가 있었다: 기준을 같은 식으로 산토끼에 옮겼다)
- 나타난 자리: 그 청크 안, 상세 창 안, 산 사람 몸통에서 30 m 넘게. 질량은 바깥 계정에서 온다(장부 닫힘).
- 저장 → 복원 → 같은 때 부르기가 비트 동일하다(쌓인 몫 포함)."""
import numpy as np
from origo.w_world.world import World

MONTH = 365.25 * 86400 / 12 / 0.002


def alive(w, sp):
    return [o for o, st in w.animals.a.items() if st['alive'] and st['sp'] == sp]


def test_hares_come_back_on_the_logistic_schedule_far_from_people():
    w = World(seed=0, threads=2, nature=True); w.add_agent(0.0, 0.0, 0.0)
    K = w.nature.counts[(0, 0)]['hare']
    assert K == 3 and w.nature.counts[(0, 0)]['deer'] == 0, w.nature.counts[(0, 0)]
    for o in alive(w, 'hare_wild'): w.animals._die(o, 'test')
    t0 = w.clock.tick; w.nature.renew(t0); seen = {}; old = set(w.animals.a)
    for m in range(1, 145):
        w.nature.renew(t0 + m * MONTH)
        n = len(alive(w, 'hare_wild')); assert n <= K
        if n and n not in seen: seen[n] = m / 12
    assert set(seen) == {1, 2, 3}, seen
    for n, t in ((1, 2.21), (2, 6.45), (3, 11.18)): assert abs(seen[n] - t) <= 1 / 12 + 1e-9, seen
    assert len(alive(w, 'deer')) == 0
    T = w.core.poses64(np.array([w.agents[0]['torso']], np.uint32))[0, :2]
    for o in set(w.animals.a) - old:
        h = w.animals.a[o]['home']
        assert abs(h[0]) < 64 and abs(h[1]) < 64 and w.in_any_window(h) and np.linalg.norm(h - T) > 30.0, h
    w.ledger.check_closed()


def test_renewal_survives_save_restore():
    w = World(seed=0, threads=2, nature=True)
    for o in alive(w, 'hare_wild'): w.animals._die(o, 'test')
    t0 = w.clock.tick; w.nature.renew(t0); w.nature.renew(t0 + 20 * MONTH)
    blob = w.save(); w2 = World.restore(blob, 2)
    for x in (w, w2): x.nature.renew(t0 + 40 * MONTH)
    assert w2.state_hash() == w.state_hash() and len(alive(w2, 'hare_wild')) == len(alive(w, 'hare_wild')) == 1
