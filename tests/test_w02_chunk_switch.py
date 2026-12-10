"""상세 ↔ 집계 전환(W02 '전환은 장부 이체로만', A74, 청크 스트리밍의 장부 쪽). 기준은 돌리기 전에 적었다(장부 A):
- 상세 청크(원점)의 흙 물·질소·고인 물이 집계 청크로 합쳐지고(to_aggregate) 다시 상세 격자로 나뉜다(to_detail). 매번 장부가 닫히고(1e-9)
  배열 합 = 계정이다. 왕복에서 흙 물·질소·고인 물 총량이 그대로다(상대 1e-12).
- 집계로 있는 동안 그 청크도 한 시간 스텝으로 돈다(비·증발이 흙 물을 바꾼다). 되살린 고인 물은 가장 낮은 칸부터 찬다(수면 하나).
- 식물 기록이 있으면 집계로 넘기지 않는다(그 칸 수분이 식물 몫이다).
- 같은 시드 같은 순서 → 비트 같다."""
import numpy as np
import pytest
from origo.w_world.world import World
from origo.w_world.chunks import HALF


def totals(w):
    s = w.water.soil; f = w.water.surf; c = w.chunks; j = i = HALF; k = 0.0 if c.detail[j, i] else 1.0   # 상세일 때 그 집계 칸 값은 쓰지 않는다
    return (s.mass() + k * c.S[j, i] * c.A * 1000.0, float(s.N.sum()) + k * c.Nk[j, i] * c.A, f.mass() + k * c.W[j, i] * c.A * 1000.0)


def check(w):
    w.ledger.check_closed(); w.water.check(); w.chunks.check()


def test_round_trip_closed_and_hourly_while_aggregate():
    w = World(seed=0, threads=2); w.water.fill(-0.1)                            # 낮은 곳에 웅덩이(야영지 밖 굴곡)
    a = totals(w); w.chunks.to_aggregate(w); check(w)
    b = totals(w); assert all(abs(x - y) <= 1e-12 * max(x, 1) for x, y in zip(a, b))
    assert not w.chunks.detail[HALF, HALF] and w.water.soil.S.max() == 0
    S0 = w.chunks.S[HALF, HALF]; w.fast_forward(24 * 20); check(w); assert w.chunks.S[HALF, HALF] != S0
    c0 = totals(w); w.chunks.to_detail(w); check(w)
    c1 = totals(w); assert all(abs(x - y) <= 1e-12 * max(x, 1) for x, y in zip(c0, c1))
    s = w.water.surf
    if s.mass() > 0:
        wet = s.h > 0; eta = (s.z + s.h)[wet]; assert np.ptp(eta) < 1e-9 and (s.z[~wet] >= eta.max() - 1e-9).all()
    w.fast_forward(24); check(w)


def test_refuses_with_plants_and_is_deterministic():
    from origo.g_ecology.plants import seed_points
    a, b = World(seed=2, threads=2), World(seed=2, threads=2)
    for w in (a, b): w.chunks.to_aggregate(w); w.fast_forward(48); w.chunks.to_detail(w)
    assert a.water.soil.S.tobytes() == b.water.soil.S.tobytes() and a.state_hash() == b.state_hash()
    w = World(seed=0, threads=2); w.plants.p[0] = dict(x=0.0, y=0.0)
    with pytest.raises(RuntimeError): w.chunks.to_aggregate(w)
