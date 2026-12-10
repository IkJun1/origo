"""W03 생활 시계 배율(A140, physio_rate를 넓힘). 기준은 돌리기 전에 적었다:
- 배율 R 세계의 틱 t는 배율 1 세계의 틱 R·t와 같은 '생활 시각'이다: 하늘(해 방향·빛·날씨)이 같다(상대 1e-9).
- 한 시간 과정은 R배 자주 돈다(1_800_000 / R 틱마다). 배율 1과 2 세계를 틱 0에서 48 생활 시간 빨리감으면(배율 2는 물리 틱이 절반)
  고기 썩음 정도, 흙·지표수·지하수 계정, 집계 청크 질량이 같다(상대 1e-9).
- 동물 에너지 쓰기는 R배: 같은 물리 틱 동안 쉬는 산토끼가 쓴 에너지가 배율 2에서 배율 1의 2배(상대 1e-9).
- 동물 개체 수 회복은 생활 시간을 따른다: 배율 2에서 산토끼를 다 잡고 물리 반 달마다 부르면 첫 마리는 생활 2.21년(±1달)에 나타난다.
- 1_800_000을 정수로 나누지 못하는 배율(7)은 거부한다."""
import numpy as np
import pytest
from origo.w_world.world import World

MONTH = 365.25 * 86400 / 12 / 0.002


def test_sky_follows_life_time():
    a, b = World(seed=0, threads=2, physio_rate=1), World(seed=0, threads=2, physio_rate=2)
    for t in (123_456, 9_000_000, 40_000_000):
        la, lb = a.sky.light(2 * t), b.sky.light(t)
        assert np.allclose(la['dir'], lb['dir'], rtol=1e-9, atol=1e-12) and abs(la['sky'] / lb['sky'] - 1) < 1e-9
        wa, wb = a.hour_wx(2 * 1_800_000 * (t // 1_800_000 + 1)), b.hour_wx(900_000 * 2 * (t // 1_800_000 + 1))
        for k in ('T', 'rain', 'pet', 'wind'): assert abs(wa[k] - wb[k]) <= 1e-9 * max(abs(wa[k]), 1e-12), (k, wa[k], wb[k])


def test_fast_forward_48_life_hours_matches_rate_1():
    out = []
    for R in (1, 2):
        w = World(seed=0, threads=2, physio_rate=R)
        o = w.add_object('flesh', 'box', [0.025, 0.025, 0.025], [2.0, 2.0, 0.026], active=False)
        w.fast_forward(48)
        L = w.ledger; acc = [k for k in L.index if k[0] in ('water', 'chunk')]
        out.append((w.clock.tick, w.food.st[o]['r'], {k: L[k] for k in acc}))
    (ta, ra, ma), (tb, rb, mb) = out
    assert ta == 48 * 1_800_000 and tb == 48 * 900_000
    assert abs(ra / rb - 1) < 1e-9, (ra, rb)
    for k in ma: assert abs(ma[k] - mb[k]) <= 1e-9 * max(abs(ma[k]), 1e-6), (k, ma[k], mb[k])


def test_animal_metabolism_scales_with_rate():
    used = []
    for R in (1, 2):
        w = World(seed=0, threads=2, physio_rate=R); o = w.animals.add('hare', [3.0, 3.0, 0.0]); st = w.animals.a[o]
        e0 = st['energy']
        for _ in range(500):
            st['mode'] = 'rest'; st['until'] = w.clock.tick + 10_000; w.control_tick()
        used.append(e0 - st['energy'])
    assert used[0] > 0 and abs(used[1] / used[0] - 2) < 1e-9, used


def test_animal_renewal_follows_life_time():
    w = World(seed=0, threads=2, nature=True, physio_rate=2)
    for o in [o for o, st in w.animals.a.items() if st['alive'] and st['sp'] == 'hare_wild']: w.animals._die(o, 'test')
    t0 = w.clock.tick; w.nature.renew(t0); first = None
    for m in range(1, 40):
        w.nature.renew(int(t0 + m * MONTH / 2))
        if first is None and any(st['alive'] and st['sp'] == 'hare_wild' for st in w.animals.a.values()): first = m / 12
    assert first is not None and abs(first - 2.21) <= 1 / 12 + 1e-9, first


def test_rate_must_divide_the_hour():
    with pytest.raises(ValueError): World(seed=0, threads=2, physio_rate=7)
