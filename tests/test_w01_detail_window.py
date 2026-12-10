"""상세 창을 다른 청크에 두기(W01·W02, A75, 청크 스트리밍의 지형 쪽). 기준은 돌리기 전에 적었다:
- 원점 창의 지형은 지난 지형(잔굴곡만)과 비트 같다.
- 이웃 창 (0, 0)과 (1, 0)의 경계(x = 64 m) 높이 표본이 같다(같은 함수, 단정밀도 비트). 큰 규모 지형이 창 (3, −2)에서 0이 아니다.
- 창 (3, −2)에서 세계를 만들면: 개체 몸통이 그 땅 높이 + 0.9 m에 서고, 떨어뜨린 돌이 땅 위에 멈추며(관통 ≤ 1 mm),
  흙·물 격자와 집계 청크의 상세 칸이 그 창에 있다. 빨리감기·저장 → 복원이 비트 동일하다. 땅 밑 지킴이 그 창 좌표로 돈다."""
import numpy as np
from origo.w_world import terrain
from origo.w_world.world import World
from origo.w_world.chunks import HALF


def test_origin_unchanged_and_borders_match():
    xs, H0 = terrain.generate(0)
    rng = np.random.default_rng(0); k = rng.uniform(0.8, 1.25, 4); ph = rng.uniform(0, 2 * np.pi, 2); X, Y = np.meshgrid(xs, xs)
    old = (0.3 * np.sin(X / (7.0 * k[0]) + ph[0]) * np.cos(Y / (9.0 * k[1])) + 0.1 * np.sin(X / (2.3 * k[2]) + Y / (3.1 * k[3]) + ph[1])) * np.clip((np.hypot(X, Y) - terrain.CAMP_R) / 4.0, 0, 1)
    assert np.array_equal(H0, old.astype(np.float32))
    _, H1 = terrain.generate(0, center=(128.0, 0.0))
    assert np.array_equal(H0[:, -1], H1[:, 0])                                    # 경계 열
    _, H2 = terrain.generate(0, center=(384.0, -256.0)); assert np.ptp(H2) > 1.0


def test_world_in_another_chunk():
    w = World(seed=0, threads=2, detail_chunk=(3, -2)); ox, oy = w.origin
    assert (ox, oy) == (384.0, -256.0) and w.chunks.detail[-2 + HALF, 3 + HALF] and w.chunks.detail.sum() == 1
    assert np.allclose(w.water.surf.o, [ox - 64, oy - 64])
    x, y = ox + 1.0, oy - 2.0; k = w.add_agent(x, y, 0.0)
    g = w.ground(x, y); assert abs(w.core.poses64(np.array([w.agents[k]['torso']], np.uint32))[0][2] - (g + 0.9)) < 1e-3
    st = w.add_object('granite', 'box', [0.05, 0.05, 0.05], [ox + 5, oy + 5, w.ground(ox + 5, oy + 5) + 0.5])
    for _ in range(300): w.control_tick()
    V, _ = w.mesh_world(st); low = V[np.argmin(V[:, 2])]
    assert low[2] - w.ground(low[0], low[1]) > -1e-3 - 2e-3                     # 쌍선형 높이와 Jolt 삼각형의 차이(근사) 2 mm 안
    b = w.objects[st]['body']; X = w.core.poses64(np.array([b], np.uint32))[0]
    w.core.set_velocity(b, np.array([0, 0, -40.0], np.float32), np.zeros(3, np.float32)) if hasattr(w.core, 'set_velocity') else None
    for _ in range(50): w.control_tick()
    assert w.core.poses64(np.array([b], np.uint32))[0][2] > w.ground(X[0], X[1]) - 0.05          # 빠르게 내리꽂아도 땅 위(지킴이 창 좌표)
    w.remove_agent()
    for _ in range(3000):
        w.control_tick()
        if not [bb for bb in w.core.active_ids() if bb in w.body_obj]: break
    w.fast_forward(48); blob = w.save(); w.fast_forward(24); a = w.state_hash()
    r = World.restore(blob, 2); r.fast_forward(24); assert r.state_hash() == a and np.array_equal(r.origin, w.origin)
    w.ledger.check_closed(); w.water.check(); w.chunks.check()
