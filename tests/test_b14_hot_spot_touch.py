"""마찰 자리 온도는 그 자리에 닿아야 느낀다(A128). 기준은 돌리기 전에 적었다:
화강암 막대(12 × 4 × 2 cm)를 받침에 두고 오른손을 몸 앞으로 내밀고 손바닥을 막대 −x 끝 위에 누른다(강성 1, 1.5 cm 아래 목표). 막대에 450 K 마찰 자리(f_track 한 점)를 만든다.
- 자리가 막대 +x 끝 윗면(손바닥 가운데에서 8 cm 넘게)이면: 0.5초 동안 손 칸의 촉각 온도가 모두 막대 판 온도 ± 1 K, 손 부상 inj1이 그대로.
  (전에는 몸체 하나에 온도 하나라 손이 멀리 있는 마찰 자리 온도를 느껴 화상을 입었다: EXP01 톱질에서 조각 날이 데워지자 손 힘 상한이 0이 됐다)
- 자리가 손바닥 가운데 바로 밑 윗면이면: 0.5초 안에 손 칸 하나의 촉각 온도가 400 K 이상(자리 온도를 느낀다)."""
import numpy as np
from origo.w_world.world import World
from origo.i_interface.puppet import Puppet
from origo.i_interface import body_spec as bs
from origo.experiments.exp01 import step
from origo.o_optics.scene import quat_mat

HALF = np.array([0.06, 0.02, 0.01])


def setup(spot_under_palm):
    w = World(seed=0, threads=2); k = w.add_agent(0.0, 0.0, 0.0); p = Puppet(w, k); sc = dict(world=w, puppet=p, k=k)
    x, q, _ = p.hand_pose(1); step(sc, p.goto(1, x + [0.3, 0.0, 0.2], q=q, T=0.6)); step(sc, p.wait(0.3))   # 손을 몸 앞으로
    x, q, _ = p.hand_pose(1); R = quat_mat(np.asarray(q)[None])[0]
    palm = x + R @ [0, 0, -bs.HAND['half'][2]]                                 # 손바닥 = 손 −z 면 가운데
    c = palm + [HALF[0] - 0.03, 0.0, -HALF[2] - 0.003]                     # 손바닥 가운데가 막대 −x 끝에서 3 cm 안
    w.add_object('granite', 'box', [0.1, 0.05, 0.01], list(c - [0, 0, HALF[2] + 0.01]), static=True)
    o = w.add_object('granite', 'box', list(HALF), list(c), sleep_allowed=False)
    step(sc, p.goto(1, x - [0, 0, 0.015], q=q, T=0.3)); step(sc, p.wait(0.2))
    b = w.heat.get(o); Rb, xb = w.body_frame(o)
    at = palm if spot_under_palm else c + [HALF[0], 0.0, HALF[2]]
    at = np.array([at[0], at[1], c[2] + HALF[2]])                          # 윗면 위의 점
    b.start_spot(); b.spot_T[:] = 450.0; b.spot_A = 1e-4; b.f_track = [Rb.T @ (at - xb)]; b.f_w = [1.0]
    return w, p, sc, o, palm


def hand_T(w):
    t = w.last_touch[0, 72:96].astype(float)
    return t[:, 2][t[:, 0] > 1e-6] / t[:, 0][t[:, 0] > 1e-6]


def test_far_spot_not_felt():
    w, p, sc, o, palm = setup(False)
    assert np.linalg.norm(palm[:2] - (w.centroids([o])[0][:2] + [HALF[0], 0])) > 0.08
    inj = float(w.physio.inj1[0]); seen = []
    def tick(): seen.append((hand_T(w), w.heat.bodies[o].T[0]))
    step(sc, p.wait(0.5), on_tick=tick)
    assert any(len(T) for T, _ in seen), 'hand never touched the bar'
    assert all(np.all(np.abs(T - Tb) <= 1.0) for T, Tb in seen), [(T.round(1).tolist(), round(Tb, 1)) for T, Tb in seen if len(T)][:5]
    assert float(w.physio.inj1[0]) == inj


def test_spot_under_palm_felt():
    w, p, sc, o, _ = setup(True); hot = []
    step(sc, p.wait(0.5), on_tick=lambda: hot.append(hand_T(w).max(initial=0.0)))
    assert max(hot) >= 400.0, max(hot)
