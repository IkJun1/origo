"""G02 개체 식물·F03 흙·P06 빨리감기(위임 결정 A68·A71). 기준은 돌리기 전에 적었다(장부 A, 재현 비트 동일):
- 씨앗에서 여묾까지: 물을 준 씨앗(비 없는 날씨, 이틀마다 20 L = 하루 10 mm로 잠재 증발량보다 많다)이 150일 안에 싹 트고 자라 여문다. 여문 씨앗은 실제 물체(씨앗 재료, 몸체·장부 질량)이고 수가 유한하다
  (씨앗 질량 합 ≤ 열매로 간 생장).
- 물·빛·온도: 물을 주지 않은 씨앗은 싹 트지 않는다(덜 자람의 극단). 같은 물을 받은 그늘(3 m 판 밑) 식물과 6 K 추운 기후 식물은
  심은 지 50일(자라는 중)의 전체 질량이 물 준 식물의 80% 이하다.
- 물 수지·질량 장부는 빨리감기 내내 닫힌다(1e-9). 흙 물·질소 배열 = 장부.
- 빨리감기 중간에 저장 → 복원 → 48시간이 비트 동일하다(몸체·장부·흙 배열·식물 기록).
- 빨리감기는 이 세계(한 청크)에서 실시간 10,000배 이상이다(P06의 8 km 세계 판정은 6단계)."""
import time
import numpy as np
import pytest
from origo.w_world.world import World
from origo.g_ecology.plants import seed_points
from origo.m_matter import materials

HALF = materials.get('seed')['plant']['seed_half']
A, B, C = (8.5, 0.5), (8.5, -4.5), (-3.5, 0.5)                              # 흙 칸(1 m) 가운데


def dry_world(t_mean_off=0.0):
    w = World(seed=0, threads=2, climate=dict(rain_scale=0.0, t_mean=12.5 + t_mean_off))
    soil = w.water.soil; cut = soil.S - 0.16 * soil.depth                     # 흙을 β 0.27로 말린다(씨앗이 흙에서 물을 먹지 못한다)
    w.ledger.transfer(soil.ACCOUNT, ('external', 'world'), soil.kg(cut)); soil.S -= cut
    w.fast_forward(24 * 45)                                                    # 5월 중순
    return w


def sow(w, xy):
    return w.add_object('seed', 'hull', seed_points(HALF), [xy[0], xy[1], HALF[2] / 2 + 0.002])


def settle(w):
    for _ in range(2000):
        w.control_tick()
        if not [b for b in w.core.active_ids() if b in w.body_obj]: return


def grow(w, water_at, days, stop=None):
    for d in range(days):
        if d % 2 == 0:
            for xy in water_at: w.water.surf.add(xy[0], xy[1], 20.0, ('external', 'world'))   # 이틀마다 20 L(2 cm)를 씨앗 칸에
        w.fast_forward(24)
        if stop and stop(): return d + 1
    return days


def plant_at(w, xy):
    for pid, r in w.plants.p.items():
        if np.hypot(r['x'] - xy[0], r['y'] - xy[1]) < 0.1: return pid


@pytest.fixture(scope='module')
def fields():
    w = dry_world(); [sow(w, xy) for xy in (A, B, C)]
    w.add_object('granite', 'box', [1.5, 1.5, 0.025], [C[0], C[1], 1.0], static=True)    # 그늘 판
    settle(w)
    t0 = time.perf_counter(); h0 = w.clock.tick
    grow(w, (A, C), 50); at50 = {xy: total(w, plant_at(w, xy)) for xy in (A, C) if plant_at(w, xy) is not None}
    days = 50 + grow(w, (A, C), 100, stop=lambda: (p := plant_at(w, A)) is not None and w.plants.p[p]['stage'] == 'mature')
    speed = (w.clock.tick - h0) * 0.002 / (time.perf_counter() - t0)
    cold = dry_world(-6.0); sow(cold, A); settle(cold); grow(cold, (A,), 50)
    at50['cold'] = total(cold, plant_at(cold, A)) if plant_at(cold, A) is not None else 0.0
    return w, cold, days, speed, at50


def total(wd, p): return wd.plants.dry_mass(p) + sum(wd.ledger[('object', o)] for o in wd.plants.p[p]['seeds'])


def test_seed_to_mature_plant_and_finite_real_seeds(fields):
    w, _, days, _, _ = fields
    pa = plant_at(w, A); r = w.plants.p[pa]
    assert r['stage'] == 'mature' and days <= 150
    seeds = r['seeds']; assert 0 < len(seeds) <= materials.get('seed')['plant']['max_seeds']
    for o in seeds:
        assert w.objects[o]['material'] == 'seed' and w.objects[o]['body'] is not None and w.ledger[('object', o)] > 0
    fruit_gain = sum(w.ledger[('object', o)] for o in seeds) + w.ledger[('plant', pa, 'fruit')]
    assert sum(w.ledger[('object', o)] for o in seeds) <= fruit_gain <= r['gain']
    assert len(w.plants.attached(pa)) == len(seeds)                            # 꼭지에 달려 있다
    w.ledger.check_closed(); w.water.check(); w.air.check()


def test_water_light_temperature_change_growth(fields):
    w, cold, _, _, at50 = fields
    pa, pb, pc = plant_at(w, A), plant_at(w, B), plant_at(w, C)
    assert pb is None                                                           # 물을 주지 않은 씨앗은 싹 트지 않았다
    assert pc is not None and at50[C] <= 0.8 * at50[A], at50                    # 그늘
    assert at50['cold'] <= 0.8 * at50[A], at50                                  # 추위
    assert w.plants.p[pc]['light'] < 0.8 * w.plants.p[pa]['light']              # 그늘이 받은 빛이 적다
    cold.ledger.check_closed(); cold.water.check()


def test_fast_forward_speed(fields):
    assert fields[3] >= 10_000, fields[3]


def test_restore_mid_growth_bit_identical():
    w = World(seed=1, threads=2); w.fast_forward(24 * 50); sow(w, A); settle(w)
    w.fast_forward(24 * 30); assert w.plants.p
    blob = w.save(); w.fast_forward(48); a = (w.state_hash(), w.water.soil.S.tobytes(), w.water.soil.N.tobytes(), repr(w.plants.p))
    w2 = World.restore(blob, 2); w2.fast_forward(48)
    assert (w2.state_hash(), w2.water.soil.S.tobytes(), w2.water.soil.N.tobytes(), repr(w2.plants.p)) == a


def test_fast_forward_refuses_agents_and_moving_bodies():
    w = World(seed=0, threads=2); w.add_agent(0, 0, 0)
    with pytest.raises(RuntimeError): w.fast_forward(1)
    w.remove_agent(); sow(w, A)
    with pytest.raises(RuntimeError): w.fast_forward(1)                         # 막 놓은 씨앗은 깨어 있다
    settle(w); w.fast_forward(1)
