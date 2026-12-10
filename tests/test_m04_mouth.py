"""입 촉각과 먹을 수 없는 것 씹기(A127). 기준은 돌리기 전에 적었다:
- 입 촉각(감각 mouth_touch = 닿음, 온도 K, 물었을 때 들어간 깊이 m): 쥔 화강암 상자(3 cm)를 입에 대면 닿음 1, 온도 = 공기 온도 ± 0.5 K.
  먹기를 3초 켜면 물지 못한다(eaten 0, 물체 질량 그대로). 깊이는 무는 틱에 0보다 크고 1e-4 m 밑(돌에 이가 들어가지 않는다).
  상자를 입에서 5 cm 앞으로 빼면 닿음 0, 온도 = 공기 온도, 깊이 0.
- 먹을 수 없지만 무른 것(가죽 상자, 영률 50 MPa)은 문다: 11초 동안 한 입(10 g ± 2%), eaten = (10 g, 수분 0, 에너지 0, 독성 0),
  몸 먹은 것 계정이 10 g 늘고 위 에너지(gut_E)는 그대로. 그 입의 깊이 = 1 cm(상한). 장부 닫힘.
- 큰 면의 가운데: 20 × 20 cm 면을 가진 고기 판(4 cm 두께)의 면 가운데를 입에 대면 11초 안에 한 입 문다(가장 가까운 꼭짓점은 14 cm 밖: 예전 꼭짓점 판정으로는 못 물었다).
  (처음 적은 13초는 계산 착오였다: 첫 입이 0초, 다음 입이 12초라 13초면 두 입이다. 한 입 기준은 그대로 두고 시간을 11초로 고쳤다.)"""
import numpy as np
from origo.w_world.world import World
from origo.i_interface.puppet import Puppet
from origo.i_interface import body_spec as bs
from origo.i_interface import contract
from origo.experiments.exp01 import step
from origo.experiments.exp06 import body_point
from origo.c_chem.eating import account
from origo.f_fluids.wading import MOUTH


def hold_at_mouth(w, p, k, mat, half, ahead=-0.005, h=1):
    """손 h로 상자(반 크기 half)를 쥐고, 상자의 몸 쪽(−x) 면 가운데가 입보다 ahead m 앞에 오게 든다(음수면 입이 상자 안)."""
    x, _, _ = p.hand_pose(h)
    o = w.add_object(mat, 'box', list(half), x + [0, 0, -bs.HAND['half'][2] - 0.002 - half[2]], sleep_allowed=False); w.core.grip(k, h)
    sc = dict(world=w, puppet=p, k=k); step(sc, p.wait(0.5)); assert p.held(h) == w.objects[o]['body']
    _, q, _ = p.hand_pose(h)
    hand = MOUTH + [half[0] + ahead, 0.0, half[2] + 0.002 + bs.HAND['half'][2]]
    step(sc, p.goto(h, body_point(p, hand), q=q, T=1.0)); step(sc, p.wait(0.5))
    return o


def senses(w): return contract.build_senses(w, w.clock.tick, -1)


def run_eat(w, p, k, s):
    """먹기를 s초 켠다. 반환: 문 틱의 eaten, 무는 틱(깊이 > 0)의 mouth_touch 목록."""
    sc = dict(world=w, puppet=p, k=k); w.bodywater.eat = np.array([True]); E, M = [], []
    def tick():
        S = senses(w)
        if S['eaten'][0][0] > 0: E.append(S['eaten'][0].copy())
        if S['mouth_touch'][0][2] > 0: M.append(S['mouth_touch'][0].copy())
    step(sc, p.wait(s), on_tick=tick); w.bodywater.eat = np.array([False]); return E, M


def test_lips_feel_stone_and_cannot_bite_it():
    w = World(seed=0, threads=2); k = w.add_agent(0.0, 0.0, 0.0); p = Puppet(w, k)
    o = hold_at_mouth(w, p, k, 'granite', [0.015, 0.015, 0.015]); m0 = w.ledger[('object', o)]
    S = senses(w); air = S['air_temp'][0]
    assert S['mouth_touch'][0][0] == 1 and abs(S['mouth_touch'][0][1] - air) < 0.5, S['mouth_touch']
    E, M = run_eat(w, p, k, 3.0)
    assert E == [] and w.ledger[('object', o)] == m0 and M and all(0 < m[2] < 1e-4 for m in M), (E, M)
    _, q, _ = p.hand_pose(1); x, _, _ = p.hand_pose(1); c, qt = p.torso()
    from origo.o_optics.scene import quat_mat
    step(dict(world=w, puppet=p, k=k), p.goto(1, x + quat_mat(np.asarray(qt)[None])[0] @ [0.05, 0, 0], q=q, T=0.5)); step(dict(world=w, puppet=p, k=k), p.wait(0.3))
    S = senses(w); assert S['mouth_touch'][0][0] == 0 and abs(S['mouth_touch'][0][1] - S['air_temp'][0]) < 1e-6 and S['mouth_touch'][0][2] == 0, S['mouth_touch']
    w.ledger.check_closed()


def test_chew_hide_no_nutrition():
    w = World(seed=0, threads=2); k = w.add_agent(0.0, 0.0, 0.0); p = Puppet(w, k)
    hold_at_mouth(w, p, k, 'hide', [0.015, 0.015, 0.015])
    gE = w.physio.gut_E[k]; acc = account(k); f0 = w.ledger[acc] if acc in w.ledger.index else 0.0
    E, M = run_eat(w, p, k, 11.0)
    assert len(E) == 1 and abs(E[0][0] - 0.01) < 2e-4 and E[0][1] == 0 and E[0][2] == 0 and E[0][3] == 0, E
    assert abs(w.ledger[acc] - f0 - E[0][0]) < 1e-4 and w.physio.gut_E[k] <= gE, (w.ledger[acc], f0, w.physio.gut_E[k], gE)
    assert any(abs(m[2] - 0.01) < 1e-9 for m in M), M
    w.ledger.check_closed()


def test_bite_middle_of_big_face():
    w = World(seed=0, threads=2); k = w.add_agent(0.0, 0.0, 0.0); p = Puppet(w, k)
    o = hold_at_mouth(w, p, k, 'flesh', [0.02, 0.1, 0.1])
    from origo.o_optics.scene import quat_mat
    V = w.mesh_world(o)[0]; c, qt = p.torso(); mouth = c + quat_mat(np.asarray(qt)[None])[0] @ MOUTH
    assert np.linalg.norm(V - mouth, axis=1).min() > 0.10
    E, _ = run_eat(w, p, k, 11.0)
    assert len(E) == 1 and abs(E[0][0] - 0.01) < 2e-4, E
