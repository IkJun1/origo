"""식중독(BP 보충, A120). 썩은 것을 먹은 독성(먹은 질량 × 썩음 정도, 감각 eaten[3])이 몸에 닿는다. 기준은 돌리기 전에 적었다:
- 독성 0.05(반쯤 썩은 고기 100 g)와 2.5 MJ·물 0.07 kg을 먹은 개체(28 °C, 마실 물 있음): 아픔 신호가 4~24시간 사이에 0.9 넘게 오르고,
  4일 뒤에는 0.2 밑으로 내려온다. 12시간 안에 한 번 넘게 토하고, 8시간 뒤 저장 에너지(위 + 글리코겐 + 지방)가 같은 것을 갓 잡은 고기로 먹은
  개체보다 토한 때 위에 있던 에너지만큼(± 10 J) 적다. 3일 동안 1 kg 넘게 더 마신다(설사).
  (처음 기준은 '1 MJ 넘게 적다'였다: 먹자마자 토한다고 본 값이다. 잠복 두 단계를 넣자 첫 토함이 4~5시간 뒤라 위에 0.86 MJ만 남아 있었다.
  기준을 풀지 않고 잃은 양을 정확히 맞추는 것으로 바꿨다, A120.)
- 같은 것을 갓 잡은 고기로(독성 0) 먹은 개체는 아프지 않고(아픔 0) 토하지 않는다.
- 적은 독성 0.002(조금 썩은 고기 20 g)는 토하지 않고 아픔이 0.2를 넘지 않는다.
- 아픈 동안 저장 → 복원 → 계속이 비트 동일하다. 장부가 닫힌다.
- 먹기 경로: 썩은 고기를 물면 먹은 독성이 위의 독성(gut_tox)에 그대로 들어간다(`test_m04_eating`)."""
import numpy as np
from origo.w_world.world import World
from origo.b_body import physiology as P
from test_b01_physiology import stores, DAY

PAIN = 5


def sick_run(doses, hours, dt=60.0):
    w = World(seed=0, threads=2)
    for i in range(len(doses)): w.add_agent(3.0 * i, 0.0, 0.0)
    p = w.physio; drunk = np.zeros(len(doses)); vom = [[] for _ in doses]; pain = []; lost = np.zeros(len(doses))
    for k, d in enumerate(doses):
        w.ledger.transfer(('external', 'world'), P.food_acc(k), 0.1); p.ingest(k, 0.07, 2.5e6, d)
    t = 0.0; at8 = None
    while t < hours * 3600:
        w.air.T[:] = P.K0 + 28.0
        for k in range(len(doses)):
            need = P.WATER0 - w.ledger[P.water_acc(k)] + p.bladder[k]
            if need > 0: w.ledger.transfer(('external', 'world'), P.water_acc(k), need); drunk[k] += need
        n0 = len(p.log); p.step(dt); t += dt
        for e in p.log[n0:]:
            if e[3] == 'vomit':
                vom[e[1]].append(t)
                if t <= 8 * 3600: lost[e[1]] += e[5]
        pain.append((t, p.sig[:, PAIN].copy()))
        if at8 is None and t >= 8 * 3600: at8 = stores(p).copy()
    return w, p, drunk, vom, pain, at8, lost


def test_rotten_meat_sickens_vomits_dehydrates_and_recovers():
    w, p, drunk, vom, pain, at8, lost = sick_run([0.05, 0.0, 0.002], 4 * 24)
    T = np.array([t for t, _ in pain]); S = np.array([s for _, s in pain])
    i = int(np.argmax(S[:, 0] > 0.9)); assert S[i, 0] > 0.9 and 4 * 3600 <= T[i] <= 24 * 3600, (T[i] / 3600, S[:, 0].max())
    assert S[-1, 0] < 0.2, S[-1, 0]
    assert vom[0] and vom[0][0] <= 12 * 3600, vom[0]
    assert lost[0] > 0 and abs((at8[1] - at8[0]) - lost[0]) < 10.0, (at8[1] - at8[0], lost)
    assert drunk[0] - drunk[1] > 1.0, drunk
    assert (S[:, 1] == 0).all() and not vom[1]
    assert not vom[2] and S[:, 2].max() <= 0.2, S[:, 2].max()
    w.ledger.check_closed()


def test_restore_while_sick_bit_identical():
    w = World(seed=0, threads=2); k = w.add_agent(0.0, 0.0, 0.0)
    w.ledger.transfer(('external', 'world'), P.food_acc(k), 0.1); w.physio.ingest(k, 0.07, 2.5e6, 0.05)
    for _ in range(300): w.control_tick()
    blob = w.save()
    for _ in range(300): w.control_tick()
    h = (w.state_hash(), w.physio.gut_tox.tobytes(), w.physio.tox.tobytes())
    w2 = World.restore(blob, 2)
    for _ in range(300): w2.control_tick()
    assert (w2.state_hash(), w2.physio.gut_tox.tobytes(), w2.physio.tox.tobytes()) == h
