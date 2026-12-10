"""C04 익힌 음식의 이득(A138). 기준은 돌리기 전에 적었다:
- 익음이 물을 뺀다: 날고기(수분 74%)가 익은 고기(65%)로 바뀌는 순간 덩이 질량이 keep = (1 − 0.74)/(1 − 0.65)배가 되고, 빠진 물은 공기 수증기 계정으로 간다
  (수증기 증가 = 익은 질량 × (1 − keep)/keep ± 1e-9 kg). 코어 질량 = 장부 질량(±1e-6 상대). 먹을 에너지(질량 × food.E)는 날것의 0.98배 ±1%(익혀도 에너지가 생기지 않는다).
  그래도 소화 비용을 뺀 순 에너지는 익힌 쪽이 0~5% 많다. 장부 닫힘.
- 익히면 미생물이 죽는다: 익기 전 썩음 정도 r_k의 독성은 HEAT_STABLE 몫만 남고(±1e-12), 익은 뒤 더 썩은 몫은 그대로 독성이다.
- 소화 비용(식이 열 생성, 32 °C 고요한 공기라 떨지 않는다): 같은 에너지 E를 먹어도 8시간 뒤 저장(위 + 글리코겐 + 지방)에 든 몫은 안 먹은 개체 대비
  E × (1 − sda) ± 1 J(날고기 sda 0.20, 익은 고기 0.17). 나머지는 몸 열이 되어 한 시간 뒤 먹은 개체의 체온이 더 높다."""
import numpy as np
from origo.w_world.world import World
from origo.m_matter import materials
from origo.b_body import physiology as P
from origo.c_chem.food import HEAT_STABLE


def test_cooking_drives_out_water_kills_microbes_and_makes_no_energy():
    w = World(seed=0, threads=2); o = w.add_object('flesh', 'box', [0.025, 0.025, 0.025], [0.0, 0.0, 0.026])
    for _ in range(200): w.control_tick()
    raw, ck = materials.get('flesh'), materials.get('cooked_flesh')
    keep = (1 - raw['food']['water']) / (1 - ck['food']['water'])
    m0 = w.ledger[('object', o)]; vap = w.air.account('vapor'); v0 = w.ledger[vap] if vap in w.ledger.index else 0.0
    w.food._state(o)['r'] = 0.3
    w.heat.get(o).T[:] = 345.0
    for _ in range(100):
        w.food.heat_tick(10.0)
        if w.objects[o]['material'] == 'cooked_flesh': break
    assert w.objects[o]['material'] == 'cooked_flesh'
    m1 = w.ledger[('object', o)]
    assert abs((w.ledger[vap] - v0) - m1 * (1 - keep) / keep) < 1e-9, (w.ledger[vap] - v0, m1)
    assert abs(w.core.spec(w.objects[o]['body'])['mass'] / m1 - 1) < 1e-6
    ratio = m1 * ck['food']['E'] / (m0 * raw['food']['E']); assert abs(ratio / 0.98 - 1) < 0.01, ratio
    net_raw = m0 * raw['food']['E'] * (1 - raw['food']['sda']); net_ck = m1 * ck['food']['E'] * (1 - ck['food']['sda'])
    assert 0 < net_ck / net_raw - 1 < 0.05, net_ck / net_raw
    assert abs(w.food.toxicity(o) - 0.3 * HEAT_STABLE) < 1e-12, w.food.toxicity(o)
    w.food.hourly(dict(T=293.15)); r = w.food.st[o]['r']
    assert r > 0.3 and abs(w.food.toxicity(o) - (r - 0.3 * (1 - HEAT_STABLE))) < 1e-12
    w.ledger.check_closed()


def test_digestion_cost_becomes_body_heat_and_is_lower_when_cooked():
    w = World(seed=0, threads=2, physio_rate=1.0)
    for i in range(3): w.add_agent(2.0 * i, 0.0, 0.0)
    p = w.physio; stores = lambda: p.gut_E + p.gly + p.fat; E0 = stores().copy(); E = 2.5e6
    sda = [materials.get(m)['food']['sda'] for m in ('flesh', 'cooked_flesh')]
    for k in range(2):
        w.ledger.transfer(('external', 'world'), P.food_acc(k), 0.5); p.ingest(k, 0.35, E, 0.0, sda[k])
    t = 0.0; T1 = None
    while t < 8 * 3600:
        w.air.T[:] = P.K0 + 32.0; p.step(60.0); t += 60.0
        if T1 is None and t >= 3600: T1 = p.T.copy()
    d = stores() - E0
    for k in range(2): assert abs((d[k] - d[2]) - E * (1 - sda[k])) < 1.0, (k, d[k] - d[2], E * (1 - sda[k]))
    assert T1[0] > T1[1] > T1[2], T1
    w.ledger.check_closed()
