"""몸과 물(A102). 기준은 돌리기 전에 적었다:
- 걷기 상한 V = 0.53 M^−0.19(M = d²/2 + v²d/g): 0.1 m 1.45 ± 0.05, 0.4 m 0.86 ± 0.03, 0.9 m 0.63 ± 0.03 m/s, 마른 땅은 상한 없음.
- 무릎 깊이(0.4 m ± 0.1) 물에서 3 m/s로 걸으라 해도 1초 뒤 몸통 속도 ≤ 그 깊이 상한 × 1.05. 감각 water[0]은 그 수심(±2 cm).
- 깊이 2 m 물에서는 3초 안에 떠서 눈이 수면 위 12 cm(± 3 cm, 감각 water[1] ≈ −0.12)이고 속도 ≤ 0.53 × 1.05 m/s. 물에서 나오면 다시 서고 1.5초 뒤 3 m/s 명령에 2.5 m/s를 넘는다.
- 물가에서 먹기 명령: 서 있으면 마시지 못한다. 쪼그려 앉아 앞 0.5 m에 물이 있으면 2초에 20 g(± 2 g)을 마시고 감각 eaten에 질량·수분이 온다.
- 쥔 그릇 입구를 입 가까이 들고 먹기 명령이면 그릇 물이 준다. 장부 닫힘. 저장 → 복원 → 계속이 비트 동일(먹기 켠 채)."""
import numpy as np
from origo.w_world.world import World
from origo.f_fluids.wading import wade_speed, SWIM, FLOAT_D
from origo.i_interface import contract
from origo.i_interface import body_spec as bs


def test_wade_speed_formula():
    assert abs(wade_speed(0.1) - 1.45) < 0.05 and abs(wade_speed(0.4) - 0.86) < 0.03 and abs(wade_speed(0.9) - 0.63) < 0.03
    assert wade_speed(0.0) == np.inf and abs(SWIM - 0.53) < 0.01 and abs(FLOAT_D - 1.43) < 1e-9


def walk(w, k, vx, n):
    r = np.stack([contract.zero_row()]); r[0, 0] = vx
    for _ in range(n): w.control_tick(r)
    X = w.core.poses64(np.array([w.agents[k]['torso']], np.uint32))[0]; return X


def senses(w): return contract.build_senses(w, w.clock.tick, -1)


def test_wading_and_floating():
    w = World(seed=0, threads=2); k = w.add_agent(0.0, 0.0, 0.0); g = w.ground(0.0, 0.0)
    w.water.fill(g + 0.4)
    X = walk(w, k, 3.0, 100); d = w.bodywater.depth[k]
    assert 0.3 < d < 0.5 and np.hypot(*X[7:9]) <= wade_speed(d) * 1.05, (d, X[7:10])
    assert abs(senses(w)['water'][0, 0] - d) < 0.02
    w2 = World(seed=0, threads=2); k = w2.add_agent(0.0, 0.0, 0.0); w2.water.fill(g + 2.0)
    X = walk(w2, k, 3.0, 300); x = X[:3]; s = w2.water.surf.surface(x[0], x[1])[0]
    eye = x[2] + bs.EYE_Z - bs.TORSO['z']
    assert abs(eye - s - 0.12) < 0.03 and np.hypot(*X[7:9]) <= SWIM * 1.05, (eye - s, X[7:10])
    assert abs(senses(w2)['water'][0, 1] + 0.12) < 0.03
    S = w2.water.surf; w2.ledger.transfer(S.ACCOUNT, ('external', 'world'), w2.ledger[S.ACCOUNT]); S.h[:] = 0.0; S.hu[:] = 0.0; S.hv[:] = 0.0; S.reset_box()   # 물이 빠지면 다시 선다
    X = walk(w2, k, 0.0, 300); x = X[:3]
    assert abs(x[2] - (w2.ground(x[0], x[1]) + bs.TORSO['z'])) < 0.05, x
    X = walk(w2, k, 3.0, 150); assert np.hypot(*X[7:9]) > 2.5, X[7:10]       # 물에서 나오면 속도 상한이 풀린다
    w.ledger.check_closed(); w2.ledger.check_closed()


def test_drink_at_bank_and_from_bowl():
    w = World(seed=0, threads=2); k = w.add_agent(0.0, 0.0, 0.0); g = w.ground(0.0, 0.0); s = w.water.surf
    x0 = s.o[0] + np.arange(s.h.shape[1]) + 0.5
    w.water.fill(g + 0.1, mask=np.broadcast_to(x0 > 0.3, s.h.shape))
    w.bodywater.eat = np.array([True]); acc = w.bodywater.account(k); m_stand = w.ledger[acc]
    walk(w, k, 0.0, 200)
    assert w.ledger[acc] <= m_stand                                         # 서서는 입이 닿지 않는다(몸 물은 숨·피부로 줄기만 한다, B 생리)
    w.posture[:] = 1; walk(w, k, 0.0, 120)                                  # 쪼그려 앉는다(0.75 m, 약 1.1 s)
    m0 = w.ledger[acc] if acc in w.ledger.index else 0.0
    blob = w.save(); walk(w, k, 0.0, 200); got = w.ledger[acc] - m0
    assert abs(got - 0.02) < 0.002, got
    e = senses(w)['eaten'][0]; assert abs(e[0] - 1e-4) < 1e-6 and e[1] == e[0], e
    h = w.state_hash(); w2 = World.restore(blob, 2); walk(w2, k, 0.0, 200); assert w2.state_hash() == h
    w.ledger.check_closed()


def test_drink_from_held_bowl():
    from origo.experiments import exp06
    from origo.experiments.exp01 import step
    sc = exp06.build(sow_days=0); w, p = sc['world'], sc['puppet']; rec = {}; con = w.water.containers; o = sc['bowl']
    def pick_and_drink():
        gen = exp06.water_seed(sc, rec)
        for _ in gen:
            yield
            if rec.get('bowl_picked'): break
        x, q, _ = p.hand_pose(1)
        yield from p.goto(1, exp06.body_point(p, [0.24, -0.02, 0.68]), q=q, T=1.0)
        m0 = w.ledger[con.account(o)]; w.bodywater.eat = np.array([True])
        yield from p.wait(2.0)
        rec['drunk'] = m0 - w.ledger[con.account(o)]
    step(sc, pick_and_drink())
    assert rec['bowl_picked'] and abs(rec['drunk'] - 0.02) < 0.003, rec
    w.ledger.check_closed()
