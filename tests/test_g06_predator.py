"""G06 포식자(A141, 표범 꼴, 기본 꺼짐). 기준은 돌리기 전에 적었다(값은 g_ecology/predators):
- 꺼져 있으면(기본) 해 질 녘이 와도 찾아오지 않는다.
- 해 질 녘마다 찾아올 확률 = 1 − exp(−VISIT)(VISIT 0.04/밤): 해 질 녘 2,000번의 비율이 그 ± 0.013(3σ) 안.
- 홀로 선 사람에게 40 m에서 나타난 배고픈 표범은 몰래 다가가다 덮쳐 문다: 60초 안에 몸통 부상 ≥ BITE_HURT.
  덮친 충돌 자체로는 다치지 않는다(표범과의 충돌로 생긴 부상 기록이 없다: 무는 거리에서 멈추도록 줄인다). 막지 않으면 180초 안에 죽고,
  표범은 배가 불러 떠나 가장 가까운 사람(사체 자리)에게서 LEAVE_D 밖이면 없어진다. 장부 닫힘.
- 외따로운 사람을 고른다: 28 m에 혼자인 사람과 25 m에 둘이 붙어 선 사람(점수 25 + 5) 가운데 혼자인 사람.
- 다친 표범(damage ≥ HURT_LEAVE)은 사냥을 그만두고 떠난다(1초 안에 mode 'leave').
- 사냥 중 저장 → 복원 → 계속이 비트 동일하다."""
import numpy as np
from origo.w_world.world import World
from origo.i_interface import contract
from origo.g_ecology import predators as PR

CT = 5


def run(w, seconds, stop=None):
    C = np.tile(contract.zero_row(), (len(w.agents), 1)) if w.agents else None
    for _ in range(int(seconds / (CT * 0.002))):
        w.control_tick(C if C is None or len(C) == len(w.agents) else np.tile(contract.zero_row(), (len(w.agents), 1)))
        if stop is not None and stop(): return True
    return False


def leopards(w): return [o for o, st in w.animals.a.items() if st['sp'] == 'leopard' and st['alive']]


def test_off_by_default_and_visit_rate():
    w = World(seed=0, threads=2); w.add_agent(0.0, 0.0, 0.0)
    for k in range(50): w.predators.dusk(k)
    assert not leopards(w)
    w = World(seed=0, threads=2, predators=1)
    p = np.mean([w.predators.visits(k) for k in range(2000)]); want = 1 - np.exp(-PR.VISIT)
    assert abs(p - want) < 0.013, (p, want)


def test_hunts_a_lone_person_by_biting_then_leaves():
    w = World(seed=0, threads=2, predators=1); w.add_agent(0.0, 0.0, 0.0); run(w, 1.0)
    o = w.predators.spawn(np.array([40.0, 0.0])); assert o is not None
    assert run(w, 60.0, lambda: w.physio.inj_t[0] >= PR.BITE_HURT), w.physio.inj_t
    assert not [r for r in w.physio.log if r[3] == 'blunt' and r[2] == -1], [r for r in w.physio.log][:5]
    assert run(w, 180.0, lambda: bool(w.physio.dead.all()) if len(w.physio.dead) else True)
    assert not [r for r in w.physio.log if r[3] == 'blunt' and r[2] == -1] and not [r for r in w.animals.log if r[2] == 'blunt'], (w.physio.log, w.animals.log)
    assert run(w, 240.0, lambda: o not in w.animals.a), w.animals.a.get(o)
    w.ledger.check_closed()


def test_picks_the_isolated_person():
    w = World(seed=0, threads=2, predators=1)
    w.add_agent(28.0, 0.0, 0.0); w.add_agent(-25.0, 0.3, 0.0); w.add_agent(-25.0, -0.3, 0.0); run(w, 1.0)
    o = w.predators.spawn(np.array([0.0, 40.0])); run(w, 0.5)
    assert w.animals.a[o]['target'] == ('agent', w.agents[0]['torso']), w.animals.a[o]['target']


def test_wounded_predator_leaves():
    w = World(seed=0, threads=2, predators=1); w.add_agent(0.0, 0.0, 0.0); run(w, 1.0)
    o = w.predators.spawn(np.array([30.0, 0.0])); run(w, 2.0)
    w.animals.a[o]['damage'] = PR.HURT_LEAVE
    assert run(w, 1.0, lambda: w.animals.a[o]['mode'] == 'leave')


def test_save_restore_mid_hunt():
    w = World(seed=0, threads=2, predators=1); w.add_agent(0.0, 0.0, 0.0); run(w, 1.0)
    w.predators.spawn(np.array([20.0, 0.0])); run(w, 3.0)
    blob = w.save(); run(w, 3.0); h = w.state_hash()
    w2 = World.restore(blob, 2); run(w2, 3.0)
    assert w2.state_hash() == h


def test_kills_and_eats_a_hare():
    """사람이 없으면 산토끼를 사냥한다: 60초 안에 산토끼가 상처로 죽고, 표범은 그 사체에서 min(FEED, 사체의 절반) kg을 먹고 떠난다. 장부 닫힘."""
    w = World(seed=0, threads=2, predators=1); h = w.animals.add('hare', [0.0, 0.0, 0.0]); run(w, 1.0)
    m0 = w.ledger[('object', h)]; o = w.predators.spawn(np.array([20.0, 0.0]))
    assert run(w, 60.0, lambda: not w.animals.a[h]['alive']), w.animals.a[h]
    assert w.animals.a[h]['cause'] == 'wounds'
    assert run(w, 5.0, lambda: any(r[1] == o and r[2] == 'fed' for r in w.animals.log))
    assert abs(w.ledger[('object', h)] - (m0 - min(PR.FEED, 0.5 * m0))) < 1e-9
    w.ledger.check_closed()


def test_placed_leopard_runs():
    """찾아옴 없이 animals.add로 바로 놓은 표범(놀이터·관찰자)도 사냥 상태로 돈다: 5초 돌려 오류 없이 사람을 노린다."""
    w = World(seed=0, threads=2, predators=1); w.add_agent(0.0, 0.0, 0.0); o = w.animals.add('leopard', [20.0, 0.0, 0.0])
    run(w, 5.0); assert w.animals.a[o]['target'] == ('agent', w.agents[0]['torso'])
