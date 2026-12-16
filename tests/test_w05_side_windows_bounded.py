"""흩어진 개체가 첫 창을 못 옮겨도 곁 창이 쌓이지 않는다(A170). 4명 자연 세계 장기 실행에서 개체가 사방으로 흩어지자 'body limit reached'로 죽었다:
옛 첫 창에 잠들지 않는 물체가 있으면 move_detail이 거절되고, follow_agents가 그때 곧장 돌아가 빈 곁 창을 거두지 않았다(청크마다 몸체 약 800).
옮기려던 청크는 곁 창으로도 열지 않아 그 개체 밑에 땅이 없었다. 기준은 돌리기 전에 적었다:
- 첫 창 (0, 0)에 잠들지 않는 돌 하나, 가짜 몸통 3개를 세 방향으로 한 청크씩 4번 옮긴다. 옮길 때마다 follow_agents, 물리 2초(새 창 나무 이음이
  깨운 몸체가 잠든다), 다시 follow_agents(실제로는 제어 틱마다 부른다).
- 매번 곁 창은 3개 이하(개체가 든 청크 수), 모든 몸통이 첫 창이나 곁 창 안에 있다."""
import numpy as np
from origo.w_world.world import World


def test_side_windows_bounded_when_detail_cannot_move():
    w = World(seed=0, threads=2, nature=True)
    w.add_object('granite', 'box', [0.05] * 3, [3.0, 3.0, w.ground(3, 3) + 1.0], sleep_allowed=False)   # 옛 첫 창에 늘 깨어 있다
    fake = [w.objects[w.add_object('granite', 'box', [0.1] * 3, [0, 0, 50.0], sleep_allowed=False)]['body'] for _ in range(3)]
    for i in range(3): w.add_agent(10.0 + 2 * i, 10.0, 0.0)
    for a, b in zip(w.agents, fake): a['torso'] = b
    w.__dict__.pop('_torso_ids', None)
    for step in range(1, 5):
        for b, d in zip(fake, [(1, 0), (0, 1), (-1, -1)]):
            w.core.set_pose(b, np.array([128.0 * d[0] * step, 128.0 * d[1] * step, 50.0]), np.array([1, 0, 0, 0], np.float32))
        w.follow_agents(); w.core.advance(1000); w.follow_agents()
        X = w.core.poses64(np.array(fake, np.uint32))
        covered = [w.in_window(x) or any(w.in_window(x, sd['origin']) for sd in w.side.values()) for x in X]
        assert len(w.side) <= 3 and all(covered), (step, w.detail_chunk, sorted(w.side), covered)
