"""장시간 정성 검사(ACCURACY_TARGET '장시간 정성 검사', 6단계 장기 실행의 상세 쪽). 기준은 돌리기 전에 적었다:
- 흙·날씨·공기가 도는 세계에서 모의 10분: 5단 쌓은 돌이 서 있고(각 단 수평 어긋남 ≤ 2 mm, 관통 ≤ 1 mm), 떨어뜨린 돌 20개 더미가 모두 잠들고
  1분 뒤와 10분 뒤 자세 차이가 1 mm 안이다(기어가지 않는다). NaN 0, 장부·흙·물·공기·청크 배열이 닫힌다(1e-9).
- (물길은 test_f01_spring_flows_out_with_closed_ledger의 5분, 연소는 EXP03·EXP05의 다 탈 때까지가 맡는다.)"""
import numpy as np
from origo.w_world.world import World


def test_ten_minutes_stack_and_pile():
    w = World(seed=0, threads=4); rng = np.random.default_rng(1)
    stack = [w.add_object('granite', 'box', [0.05, 0.05, 0.05], [3, 3, 0.0505 + 0.101 * i]) for i in range(5)]
    pile = [w.add_object('granite', 'hull', rng.normal(0, 1, (20, 3)) * [0.04, 0.03, 0.025], [-3 + rng.uniform(-0.15, 0.15), 2 + rng.uniform(-0.15, 0.15), 0.3 + 0.12 * i]) for i in range(20)]
    ids = np.array([w.objects[o]['body'] for o in stack + pile], np.uint32)
    for _ in range(6000): w.control_tick()                                    # 1분
    X1 = w.core.poses64(ids)
    for k in range(54000):                                                     # 9분 더
        w.control_tick()
        if k % 3000 == 0: w.check_state(); assert np.isfinite(w.core.poses64(ids)).all()
    X2 = w.core.poses64(ids)
    S = X2[:5]; assert np.abs(S[:, :2] - [3, 3]).max() <= 2e-3 and (np.diff(S[:, 2]) > 0.1 - 1e-3).all()
    assert np.abs(X2[:, :3] - X1[:, :3]).max() <= 1e-3 and np.abs(X2[:, 7:13]).max() <= 1e-5
    assert not [b for b in w.core.active_ids() if b in w.body_obj]
    w.ledger.check_closed(); w.water.check(); w.air.check(); w.chunks.check()
