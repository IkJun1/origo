"""Env 저장·복원(BI5)과 기록 재생(BI6). 기준은 돌리기 전에 적었다:
- 두 개체가 40스텝(걷기·손·발성을 바꾸며) 움직이는 중 25스텝에 저장하고 15스텝 더 간 관측과, 복원한 뒤 같은 15스텝을 준 관측이 비트 같다(시각 제외).
- 기록 파일(시드 + 행동 열)로 다시 돌린 관측이 처음 관측과 스텝마다 비트 같다(시각 제외)."""
import numpy as np
from origo.b_body.env import Env
from origo.b_body import contract_c as CC

FIELDS = [f for f in CC.OBS.names if f != 'vision']


def act(t):
    a = CC.still(2); a['torso'][:, 0] = 0.6 + 0.4 * np.sin(t / 7); a['torso'][:, 2] = 0.3 * np.cos(t / 5)
    a['hand_x'][:] = [[0.3, 0.25, 0.1 * np.sin(t / 3)], [0.3, -0.25, -0.1]]; a['stiff'][:] = 1.0
    if 10 <= t < 30: a['voice'][0] = [130.0, 65.0, 1.0, 700.0, 1200.0, 2600.0, 4000.0]
    return a


def same(o1, o2): return all(np.array_equal(o1[f], o2[f]) for f in FIELDS)


def test_save_restore_and_replay(tmp_path):
    env = Env(seed=3, n_agents=2, render=False, sound=True)
    try:
        obs = [env.reset()]
        for t in range(25): obs.append(env.step(act(t)))
        blob = env.save()
        for t in range(25, 40): obs.append(env.step(act(t)))
        env.record(tmp_path / 'rec.npz')
        o = env.restore(blob); assert same(o, obs[25])
        for t in range(25, 40):
            o = env.step(act(t)); assert same(o, obs[t + 1]), t
    finally:
        env.close()
    env2, obs2 = Env.replay(tmp_path / 'rec.npz')
    try:
        assert len(obs2) == len(obs) and all(same(a, b) for a, b in zip(obs, obs2))
    finally:
        env2.close()
