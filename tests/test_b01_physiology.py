"""B 생리 최소판(B_REQUIREMENTS 5절, ARCHITECTURE 15절). 기준은 돌리기 전에 적었다:
- 굶음(BP1): 28 °C(벗은 몸의 열중립 근처) 고요한 공기에서 물만 마시고 쉬면 45~75일에 죽는다(1981 단식 사망 46~73일).
- 목마름(BP2): 같은 곳에서 마시지 않으면 3~10일에 죽는다. 45 °C에서는 2일 안에 죽는다(사막 실험: 더위에서 하루~이틀).
- 추위(BP3): 0 °C 바람 5 m/s에서 하루 안에 먼저 의식을 잃고 그다음 죽는다. 28 °C에서는 하루 뒤 체온 36.5~37.5 °C.
- 먹기: 2.5 MJ를 먹은 개체와 안 먹은 개체의 저장 에너지(위 + 글리코겐 + 지방) 차이가 8시간 뒤 2.5 MJ ± 1 J. 배고픔이 더 낮다.
- physio_rate 10이면 쉬는 개체의 저장 에너지가 한 시간에 10배(±1%) 준다.
- 세계 안: 1 m/s로 20초 걸으면 선 개체보다 60 kg × 1.9 J/kg/m × 걸은 거리 ±20% 더 쓴다. 의식을 잃으면 걷기 명령에도 몸통이 10 cm 넘게 움직이지 않고,
  깨면 다시 걷는다. 물을 7% 넘게 잃으면 4 m/s 명령에도 1.4 m/s(±10%)로 걷는다. 장부 닫힘, 저장 → 복원 → 계속이 비트 동일하다(생리 상태 포함)."""
import numpy as np
from origo.w_world.world import World
from origo.i_interface import contract
from origo.b_body import physiology as P

DAY = 86400.0


def rest(n=1, rate=1.0):
    w = World(seed=0, threads=2, physio_rate=rate)
    for i in range(n): w.add_agent(2.0 * i, 0.0, 0.0)
    return w, w.physio


def run(w, p, T_c, days, dt, drink=False, stop=None):
    """세계를 돌리지 않고 생리만 dt마다 돌린다. 공기 온도는 매번 T_c(°C)로 되돌린다(공기 모듈을 돌리지 않아 몸 열이 쌓이지 않게). 죽은 날(없으면 None)."""
    t = 0.0
    while t < days * DAY:
        w.air.T[:] = P.K0 + T_c
        if drink:
            for k in range(len(p.T)):
                need = P.WATER0 - w.ledger[P.water_acc(k)] + p.bladder[k]
                if need > 0: w.ledger.transfer(('external', 'world'), P.water_acc(k), need)
        p.step(dt); t += dt
        if stop is not None and stop(p): return t / DAY
        if p.dead.all(): return t / DAY
    return None


def stores(p): return p.gut_E + p.gly + p.fat


def test_starving_with_water_dies_in_45_to_75_days():
    w, p = rest()
    d = run(w, p, 28.0, 80, 600.0, drink=True)
    assert d is not None and 45 <= d <= 75, d
    assert p.fat[0] <= 0 or p.gly[0] + p.fat[0] <= 0
    w.ledger.check_closed()


def test_thirst_kills_in_days_and_faster_in_heat():
    w, p = rest()
    d = run(w, p, 28.0, 12, 300.0)
    assert d is not None and 3 <= d <= 10, d
    assert p.deficit()[0] / P.MASS >= P.DEAD_DRY
    w, p = rest()
    d = run(w, p, 45.0, 3, 60.0)
    assert d is not None and d <= 2, d
    w.ledger.check_closed()


def test_cold_wind_knocks_out_then_kills_within_a_day_and_neutral_air_holds():
    w, p = rest(); w.air.wind = np.array([5.0, 0.0, 0.0]); seen = []
    d = run(w, p, 0.0, 1, 10.0, stop=lambda p: (seen.append(bool(p.out[0])), p.dead[0])[1])
    assert d is not None and d <= 1, (d, p.T)
    assert any(seen[:-1]), 'unconscious before death'
    w, p = rest(); run(w, p, 28.0, 1, 10.0)
    assert 36.5 <= p.T[0] - P.K0 <= 37.5, p.T - P.K0


def test_meal_energy_goes_into_stores_and_lowers_hunger():
    w, p = rest(2); E0 = stores(p).copy()
    flesh = dict(E=5.0e6, water=0.74); m = 0.5
    w.ledger.transfer(('external', 'world'), P.food_acc(0), m); p.ingest(0, m * flesh['water'], m * flesh['E'])
    run(w, p, 28.0, 8 / 24, 60.0)
    dE = (stores(p)[0] - E0[0]) - (stores(p)[1] - E0[1])
    assert abs(dE - 2.5e6) < 1.0, dE
    assert p.sig[0, 0] < p.sig[1, 0], p.sig[:, 0]
    w.ledger.check_closed()


def test_physio_rate_speeds_up_store_use():
    used = []
    for rate in (1.0, 10.0):
        w, p = rest(rate=rate); E0 = stores(p).copy(); run(w, p, 28.0, 1 / 24, 10.0); used.append(E0[0] - stores(p)[0])
    assert abs(used[1] / used[0] - 10) < 0.1, used


def walk(w, C, ticks):
    for _ in range(ticks): w.control_tick(C)


def torso_xy(w, k=0): return w.core.poses64(np.array([w.agents[k]['torso']], np.uint32))[0, :2].copy()


def test_in_world_walking_cost_limp_and_thirst_cap():
    w, p = rest(2); C = np.tile(contract.zero_row(), (2, 1)); C[0, 0] = 1.0
    x0 = torso_xy(w); E0 = stores(p).copy(); walk(w, C, 2000)
    dist = np.linalg.norm(torso_xy(w) - x0); extra = (E0[0] - stores(p)[0]) - (E0[1] - stores(p)[1])
    assert abs(extra / (P.MASS * P.WALK_COST * dist) - 1) <= 0.2, (extra, dist)
    w.ledger.check_closed()
    blob = w.save(); walk(w, C, 300); h = w.state_hash(); s1 = p.state()
    w2 = World.restore(blob, 2); walk(w2, C, 300)
    assert w2.state_hash() == h and all(np.array_equal(s1[f], w2.physio.state()[f]) for f in P.FIELDS)
    # 의식 잃음: 체온을 28 °C 밑으로 두고 1초 돌린 뒤 걷기 명령
    p.T[0] = P.COLD_OUT - 0.5; walk(w, C, 100); assert p.out[0] and p.sig[0, 6] == 0
    x0 = torso_xy(w); walk(w, C, 300); assert np.linalg.norm(torso_xy(w) - x0) < 0.1
    p.T[0] = P.T_SET; walk(w, C, 100); assert not p.out[0]
    x0 = torso_xy(w); walk(w, C, 300); assert np.linalg.norm(torso_xy(w) - x0) > 2.0
    # 물을 7% 넘게 잃음: 달리기 명령에도 걷는다
    w.ledger.transfer(P.water_acc(0), ('external', 'world'), 0.08 * P.MASS); walk(w, C, 100)
    C[0, 0] = 4.0; walk(w, C, 100); x0 = torso_xy(w); walk(w, C, 200)
    v = np.linalg.norm(torso_xy(w) - x0) / 2.0
    assert abs(v / 1.4 - 1) <= 0.1, v
    S = contract.build_senses(w, w.clock.tick, -1); assert S['body'][0, 1] == 1.0 and S['body'][1, 7] == 1.0
