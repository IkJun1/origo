"""상세 창 옮기기(청크 스트리밍, W02·W04, A76). 기준은 돌리기 전에 적었다(장부 A, 재현 비트 동일):
- 개체가 없을 때 창을 (0, 0) → (1, 0) → (0, 0)으로 옮긴다. 매번 장부·흙·물·공기·청크 배열이 닫힌다(1e-9).
- 앞 창의 잠든 물체는 몸체 없이 기록으로 얼고, 창이 돌아오면 같은 자세(비트)·질량·revision으로 되살아난다. 움직이지 않는다(순간이동 없음).
- 새 창에 들어온 개체가 그 땅 높이에 선다. 새 창에서 놓은 돌은 땅 위에 멈춘다.
- 창을 옮긴 세계의 저장 → 복원 → 빨리감기가 비트 동일하다(얼린 기록 포함).
- 개체가 있거나 깨어 있는 물체가 있으면 옮기지 않는다."""
import numpy as np
import pytest
from origo.w_world.world import World


def settle(w):
    for _ in range(3000):
        w.control_tick()
        if not [b for b in w.core.active_ids() if b in w.body_obj]: return
    raise AssertionError('did not settle')


def test_move_freeze_thaw_closed():
    w = World(seed=0, threads=2)
    st = w.add_object('granite', 'box', [0.05, 0.05, 0.05], [2.0, 1.0, 0.3]); settle(w)
    b0 = w.objects[st]['body']; X0 = w.core.poses64(np.array([b0], np.uint32))[0][:7].copy(); m0 = w.ledger[('object', st)]
    w.move_detail((1, 0)); assert w.objects[st]['body'] is None and st in w.frozen
    assert tuple(w.origin) == (128.0, 0.0) and w.chunks.detail.sum() == 1
    k = w.add_agent(130.0, 2.0, 0.0); g = w.ground(130.0, 2.0)
    assert abs(w.core.poses64(np.array([w.agents[k]['torso']], np.uint32))[0][2] - (g + 0.9)) < 1e-3
    w.remove_agent()
    rock = w.add_object('granite', 'box', [0.05, 0.05, 0.05], [140.0, 3.0, w.ground(140.0, 3.0) + 0.3]); settle(w)
    V, _ = w.mesh_world(rock); lo = V[np.argmin(V[:, 2])]; assert lo[2] - w.ground(lo[0], lo[1]) > -3e-3
    w.fast_forward(24 * 3)
    blob = w.save()
    w.move_detail((0, 0)); assert w.objects[rock]['body'] is None and w.objects[st]['body'] is not None
    b1 = w.objects[st]['body']; X1 = w.core.poses64(np.array([b1], np.uint32))[0][:7]
    assert np.array_equal(X0, X1) and w.ledger[('object', st)] == m0
    settle(w); assert np.array_equal(w.core.poses64(np.array([b1], np.uint32))[0][:7], X0)
    w.ledger.check_closed(); w.water.check(); w.air.check(); w.chunks.check()
    r = World.restore(blob, 2); w2 = World.restore(blob, 2)
    r.fast_forward(24); w2.fast_forward(24); assert r.state_hash() == w2.state_hash() and st in r.frozen and r.objects[rock]["body"] is not None
    r.move_detail((0, 0)); assert r.objects[st]['body'] is not None and np.array_equal(r.core.poses64(np.array([r.objects[st]['body']], np.uint32))[0][:7], X0)


def test_move_refuses_agents_and_awake():
    w = World(seed=0, threads=2); w.add_agent(0, 0, 0)
    with pytest.raises(RuntimeError): w.move_detail((1, 0))
    w.remove_agent(); w.add_object('granite', 'box', [0.05, 0.05, 0.05], [2.0, 1.0, 0.5])
    with pytest.raises(RuntimeError): w.move_detail((1, 0))
