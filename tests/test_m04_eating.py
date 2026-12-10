"""먹기(A103). 기준은 돌리기 전에 적었다:
- 쥔 날고기 덩이(약 110 g)를 입에 대고 먹기 명령을 30초 켜면 한 입 10 g씩 12초마다 3입(30 g ± 1 g)을 문다. 한 입 틱의 감각 eaten =
  (10 g, 수분 7.4 g, 에너지 50 kJ, 독성 0) ± 2%. 덩이는 그만큼 가벼워지고 형상이 바뀐다.
- 쥔 씨앗 덩이(3.4 g)는 앞 입을 다 씹은 뒤 통째로 삼킨다(물체가 사라지고 몸 계정에 그 질량, 에너지 = 질량 × 13.7 MJ/kg).
- 쥔 나무 막대는 먹지 않는다. 장부 닫힘. 씹는 중(다음 입 전)에 저장 → 복원 → 계속이 비트 동일."""
import numpy as np
from origo.w_world.world import World
from origo.i_interface.puppet import Puppet
from origo.i_interface import body_spec as bs
from origo.i_interface import contract
from origo.experiments.exp01 import step
from origo.experiments.exp06 import body_point
from origo.c_chem.eating import account
from origo.f_fluids.wading import MOUTH


def hold(w, p, k, mat, kind, size, h=1):
    x, q, _ = p.hand_pose(h); hz = size[2] if kind == 'box' else 0.01
    o = w.add_object(mat, kind, size, x + [0, 0, -bs.HAND['half'][2] - 0.002 - hz], sleep_allowed=False); w.core.grip(k, h)
    step(dict(world=w, puppet=p, k=k), p.wait(0.5)); assert p.held(h) == w.objects[o]['body']
    _, q, _ = p.hand_pose(h)   # 물체의 몸 쪽 면이 입보다 5 mm 뒤(입술에 닿게, A127: 예전에는 꼭짓점 8 cm 판정이라 입 앞 약 5 cm에 들었다)
    half = size if kind == 'box' else [0.01] * 3
    step(dict(world=w, puppet=p, k=k), p.goto(h, body_point(p, MOUTH + [half[0] - 0.005, 0.0, half[2] + 0.002 + bs.HAND['half'][2]]), q=q, T=1.0))
    return o


def eat_for(w, p, k, s, on_tick=None):
    sc = dict(world=w, puppet=p, k=k); w.bodywater.eat = np.array([True]); E = []
    def tick():
        e = contract.build_senses(w, w.clock.tick, -1)['eaten'][0]
        if e[0] > 0: E.append(e.copy())
        if on_tick: on_tick()
    step(sc, p.wait(s), on_tick=tick); w.bodywater.eat = np.array([False]); return E


def test_bite_meat_swallow_seed_skip_wood():
    w = World(seed=0, threads=2); k = w.add_agent(0.0, 0.0, 0.0); p = Puppet(w, k)
    o = hold(w, p, k, 'flesh', 'box', [0.025, 0.025, 0.02]); m0 = w.ledger[('object', o)]; rev0 = w.geom.get(o)['rev']
    E = eat_for(w, p, k, 30.0)
    assert len(E) == 3 and abs(w.ledger[account(k)] - 0.03) < 1e-3, (len(E), w.ledger[account(k)])
    e = E[0]; assert abs(e[0] - 0.01) < 2e-4 and abs(e[1] - 0.0074) < 1.5e-4 and abs(e[2] - 5e4) < 1e3 and e[3] == 0, e
    assert abs(m0 - w.ledger[('object', o)] - 0.03) < 1e-3 and w.geom.get(o)['rev'] == rev0 + 3
    p.release(1); step(dict(world=w, puppet=p, k=k), p.wait(0.5))
    s = hold(w, p, k, 'seed', 'box', [0.005, 0.007, 0.01]); ms = w.ledger[('object', s)]; f0 = w.ledger[account(k)]
    E = eat_for(w, p, k, 8.0)                                              # 앞 고기 한 입을 다 씹은 뒤(12초)
    assert w.objects[s]['body'] is None or s not in w.objects or ('object', s) not in w.ledger.index or w.ledger[('object', s)] == 0
    assert abs(sum(e[0] for e in E) - ms) < 1e-9 and abs(E[0][2] - ms * 1.37e7) < 1.0, E
    assert ms - 1e-4 < w.ledger[account(k)] - f0 <= ms                  # 위에 든 것은 생리가 소화한다(B, 반감 2시간)
    st = hold(w, p, k, 'wood', 'box', [0.1, 0.01, 0.01]); f1 = w.ledger[account(k)]
    assert eat_for(w, p, k, 13.0) == [] and w.ledger[account(k)] <= f1
    w.ledger.check_closed()


def test_eating_save_restore_mid_chew():
    w = World(seed=0, threads=2); k = w.add_agent(0.0, 0.0, 0.0); p = Puppet(w, k)
    hold(w, p, k, 'cooked_flesh', 'box', [0.025, 0.025, 0.02]); sc = dict(world=w, puppet=p, k=k)
    w.bodywater.eat = np.array([True]); step(sc, p.wait(3.0))
    blob = w.save(); rows = []
    step(sc, p.wait(12.0), on_tick=lambda: rows.append(p.row.copy())); h = w.state_hash()
    w2 = World.restore(blob, 2)
    for r in rows: w2.control_tick(r[None])
    assert w2.state_hash() == h and abs(w2.ledger[account(k)] - 0.02) < 1e-3


def test_taste_meat_rotten_meat_seed():
    """맛(A117): 한 입 틱의 감각 taste = 재료의 맛 성분 taste(단맛·신맛·쓴맛·감칠맛, kg/kg) + 썩음 정도 r × (0, ROT_SOUR, ROT_BITTER, 0)(단정밀도).
    물지 않은 틱은 0. 날고기는 씨앗보다 덜 달고 더 시며, 썩은 고기(r = 0.5)는 날고기보다 시고 쓰다."""
    from origo.c_chem.eating import ROT_SOUR, ROT_BITTER
    from origo.m_matter import materials
    w = World(seed=0, threads=2); k = w.add_agent(0.0, 0.0, 0.0); p = Puppet(w, k); sc = dict(world=w, puppet=p, k=k)
    def bites(s):
        w.bodywater.eat = np.array([True]); out = []
        def tick():
            S = contract.build_senses(w, w.clock.tick, -1); out.append((S['eaten'][0, 0], S['taste'][0].copy()))
        step(sc, p.wait(s), on_tick=tick); w.bodywater.eat = np.array([False])
        assert all((t == 0).all() for e, t in out if e == 0)
        return [t for e, t in out if e > 0]
    flesh = np.array(materials.get('flesh')['taste']); seed = np.array(materials.get('seed')['taste'])
    hold(w, p, k, 'flesh', 'box', [0.025, 0.025, 0.02]); T = bites(13.0)
    assert len(T) == 2 and all(np.allclose(t, flesh, rtol=1e-6, atol=0) for t in T), T
    p.release(1); step(sc, p.wait(0.5))
    o = hold(w, p, k, 'flesh', 'box', [0.025, 0.025, 0.02]); w.food.st[o] = dict(c=0.0, r=0.5, m0=w.ledger[('object', o)])
    g0 = w.physio.gut_tox[k]; T = bites(13.0); assert T and np.allclose(T[0], flesh + 0.5 * np.array([0, ROT_SOUR, ROT_BITTER, 0]), rtol=1e-6, atol=0), T
    assert abs(w.physio.gut_tox[k] - g0 - 0.5 * 0.01 * len(T)) < 2e-4, w.physio.gut_tox[k] - g0     # 식중독(A120): 먹은 독성이 위로(한 입 10 g × r 0.5, 같은 초에 흡수가 조금 시작)
    p.release(1); step(sc, p.wait(0.5))
    hold(w, p, k, 'seed', 'box', [0.005, 0.007, 0.01]); T = bites(13.0)
    assert len(T) == 1 and np.allclose(T[0], seed, rtol=1e-6, atol=0), T
    assert seed[0] > flesh[0] and flesh[1] > seed[1]
