"""고개 좌우 스위치와 고개를 따라 도는 입(A144). 기준은 돌리기 전에 적었다:
- 고개 좌우(A125)는 기본으로 꺼져 있다: `World()`에서 꼭두각시가 고개를 1 rad 돌려도 세계의 gaze_yaw는 0이다. `World(head_turn=True)`면 1 rad다(목 속도 상한(A159)으로 8 제어 틱 뒤).
  스위치는 저장·복원에 남는다.
- 입(먹기·입 촉각·마시기·목소리)은 고개를 따라 몸통 z축 둘레로 돈다: 고개 0이면 예전 자리(몸통 기준 MOUTH)와 1e-12 m 안에서 같고,
  고개 1 rad면 몸통 기준 Rz(1)·MOUTH 자리다(1e-12 m 안). 소리의 입(`acoustics.heads`)도 같은 점이다(1e-9 m 안)."""
import numpy as np
from origo.w_world.world import World
from origo.i_interface.puppet import Puppet
from origo.f_fluids.wading import MOUTH, mouth_at, quat


def test_head_turn_is_off_by_default():
    for on, want in ((False, 0.0), (True, 1.0)):
        w = World(seed=0, threads=2, head_turn=on) if on else World(seed=0, threads=2); w.add_agent(0, 0, 0); p = Puppet(w, 0)
        p.turn_head(1.0)
        for _ in range(8): p.apply(); w.control_tick()
        assert w.gaze_yaw[0] == want and w.head_turn is on
        w2 = World.restore(w.save(), 2); assert w2.head_turn is on


def test_mouth_turns_with_head():
    w = World(seed=0, threads=2, head_turn=True); w.add_agent(0, 0, 0.4)
    for _ in range(20): w.control_tick()
    X = w.core.poses64(np.array([w.agents[0]['torso']], np.uint32))[0]; x, R = X[:3], quat(X[3:7])
    assert np.abs(mouth_at(w, 0, x, R) - (x + R @ MOUTH)).max() < 1e-12
    w.gaze_yaw[0] = 1.0; m = mouth_at(w, 0, x, R)
    Rz = np.array([[np.cos(1.0), -np.sin(1.0), 0], [np.sin(1.0), np.cos(1.0), 0], [0, 0, 1]])
    assert np.abs(m - (x + R @ Rz @ MOUTH)).max() < 1e-12
    assert np.abs(w.acoustics.heads()[0][0] - m).max() < 1e-9
