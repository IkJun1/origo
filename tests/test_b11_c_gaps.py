"""C를 붙이기 전 빈틈(2026-12-03). 기준은 돌리기 전에 적었다:
① 고개 숙임 0.5 rad를 명령하면 지연(40 ms) 뒤 고유감각 gaze가 0.5 ± 0.02 rad다(잡음 0.005의 4배). 고개 좌우(gaze_yaw, A125)는 기본으로 꺼져 있어(A144)
  −0.8 rad를 명령해도 0 ± 0.02 rad이고, `Env(head_turn=True)`면 −0.8 ± 0.02 rad다(목 속도 상한 13.6 rad/s(A159)로 0.8 rad에 6틱이 더 걸려 8 → 12스텝).
② 휘두르기(L2) 중 멈추기(l2 = 5)를 보내면 2스텝 안에 l2_active가 0이 된다.
③ 렌더를 켜고 휘두르기·발성 도중 저장 → 15스텝 더 간 관측과, 스냅숏으로 복원한 뒤 같은 15스텝의 관측이 시각까지 비트 같다."""
import time
import numpy as np
from origo.b_body.env import Env
from origo.b_body import contract_c as CC

GAZE_I = sum(m for name, m in CC.PROPRIO[:[p[0] for p in CC.PROPRIO].index('gaze')])
YAW_I = sum(m for name, m in CC.PROPRIO[:[p[0] for p in CC.PROPRIO].index('gaze_yaw')])
L2_I = YAW_I + 1


def swing(a, k=0):
    a['l2'][k] = 1; a['l2_hand'][k] = 1; a['l2_args'][k] = 0; a['l2_args'][k, 0:3] = [0.45, -0.2, 0.3]; a['l2_args'][k, 3:6] = [0.45, -0.2, -0.1]; a['l2_args'][k, 6] = 3.0


def test_gaze_proprio_and_l2_stop():
    env = Env(seed=1, n_agents=1, render=False, sound=False)
    try:
        o = env.reset()
        for _ in range(3): o = env.step(CC.still(1))
        assert abs(o['proprio'][0, GAZE_I]) < 0.02
        for _ in range(8): a = CC.still(1); a['gaze'] = 0.5; o = env.step(a)
        assert abs(o['proprio'][0, GAZE_I] - 0.5) < 0.02, o['proprio'][0, GAZE_I]
        assert abs(o['proprio'][0, YAW_I]) < 0.02
        for _ in range(8): a = CC.still(1); a['gaze'] = 0.5; a['gaze_yaw'] = -0.8; o = env.step(a)   # 고개 좌우는 기본으로 꺼져 있다(A144)
        assert abs(o['proprio'][0, YAW_I]) < 0.02 and abs(o['proprio'][0, GAZE_I] - 0.5) < 0.02, o['proprio'][0, [GAZE_I, YAW_I]]
        a = CC.still(1); swing(a); o = env.step(a)
        for _ in range(3): o = env.step(CC.still(1))
        assert o['proprio'][0, L2_I] == 1
        a = CC.still(1); a['l2'][0] = CC.L2_STOP; o = env.step(a); o = env.step(CC.still(1))
        assert o['proprio'][0, L2_I] == 0
    finally:
        env.close()


def test_head_turn_switch_on():
    env = Env(seed=1, n_agents=1, render=False, sound=False, head_turn=True)
    try:
        env.reset()
        for _ in range(12): a = CC.still(1); a['gaze_yaw'] = -0.8; o = env.step(a)                 # 켜면 고개 좌우(A125)가 걸린다(지연 4틱 + 목 속도 6틱, A159)
        assert abs(o['proprio'][0, YAW_I] + 0.8) < 0.02, o['proprio'][0, YAW_I]
    finally:
        env.close()


def act(t):
    a = CC.still(2); a['torso'][:, 0] = 0.4 * np.sin(t / 7); a['torso'][:, 2] = 0.3 * np.cos(t / 5); a['stiff'][:] = 1.0
    a['hand_x'][:] = [[0.3, 0.25, 0.1 * np.sin(t / 3)], [0.3, -0.25, -0.1]]; a['gaze'] = 0.3 * np.sin(t / 9)
    if 10 <= t < 40: a['voice'][0] = [130.0, 65.0, 1.0, 700.0, 1200.0, 2600.0, 4000.0]
    if t == 20: swing(a, 1)
    return a


def test_snapshot_restore_with_render_mid_swing():
    env = Env(seed=4, n_agents=2, render=True, sound=True)
    try:
        obs = [env.reset()]
        for t in range(24): obs.append(env.step(act(t)))
        assert obs[-1]['proprio'][1, L2_I] == 1                       # 휘두르는 중에 저장한다
        blob = env.save()
        for t in range(24, 39): obs.append(env.step(act(t)))
        t0 = time.perf_counter(); o = env.restore(blob); dt = time.perf_counter() - t0
        assert all(np.array_equal(o[f], obs[24][f]) for f in CC.OBS.names)
        for t in range(24, 39):
            o = env.step(act(t))
            bad = [f for f in CC.OBS.names if not np.array_equal(o[f], obs[t + 1][f])]
            assert not bad, (t, bad)
        print('restore s', round(dt, 2))
    finally:
        env.close()
