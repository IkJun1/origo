"""B 프로세스와 B→C 계약 v1(B_REQUIREMENTS BI1~BI6, ARCHITECTURE 15.5절). 기준은 돌리기 전에 적었다:
- 계약: 관측·행동 필드 목록이 고정이고 정답 이름 조각이 없다.
- 변환: 같은 감각 묶음이면 관측이 비트 같다(잡음은 틱으로 정해진다). 촉각·고유 감각에 잡음이 있다(원래 값과 다르다).
  NaN 행동·L2 > 0·범위 밖 자세는 거부하고 그 틱 명령은 가만히, 다음 관측 rejected = 1. 정상 행동은 거부하지 않는다.
- C 예제(BI5): Env로 두 개체를 100틱 걷게 하면 관측 틱이 500이고, 두 개체 몸통 속도가 1 m/s ±10%, 거부 0.
- 결정론(BI4): 같은 시드·같은 행동 열로 두 번 돌리면 마지막 관측(시각 제외)이 비트 같다.
- 죽음(BP6): 두 개체 중 0번이 죽어 사체가 되면 러너가 멈추지 않고, 그 칸 관측의 살아 있음이 0, 다른 칸은 1이다. 그 뒤 100틱을 더 돈다."""
import threading, time
import numpy as np
from origo.b_body import contract_c as CC
from origo.b_body.bbody import BBody
from origo.b_body.env import Env
from origo.b_body.ring import CRing, OBS_SEQ, ACT_SEQ, STOP
from origo.i_interface import contract
from origo.o_optics.bus import RING
from origo.w_world.world import World

OBS_FIELDS = ('version', 'tick', 'rejected', 'vision', 'hearing', 'touch', 'proprio', 'body', 'chem', 'air', 'mouth')
ACT_FIELDS = ('version', 'tick', 'torso', 'hand_x', 'hand_q', 'hand_v', 'stiff', 'ff', 'grip', 'l2', 'l2_hand', 'l2_args', 'voice', 'gaze', 'posture', 'eat', 'gaze_yaw')


def test_contract_fields_fixed_and_no_truth_names():
    assert CC.OBS.names == OBS_FIELDS and CC.ACT.names == ACT_FIELDS and CC.N_PROPRIO == 41
    for n in CC.OBS.names + CC.ACT.names: assert not any(f in n for f in CC.FORBIDDEN), n


def senses(n=2):
    w = World(seed=0, threads=2)
    for k in range(n): w.add_agent(3.0 * k, 0.0, 0.0)
    for _ in range(30): w.control_tick(np.tile(contract.zero_row(), (n, 1)))
    w.posture[0] = 1
    for _ in range(30): w.control_tick(np.tile(contract.zero_row(), (n, 1)))
    return contract.build_senses(w, w.clock.tick, -1)


def test_transform_is_deterministic_noisy_and_rejects_bad_actions():
    S = senses(); a, b = BBody(2, 7), BBody(2, 7)
    Oa, Ob = a.sense(S), b.sense(S)
    assert all(np.array_equal(Oa[f], Ob[f]) for f in CC.OBS.names)
    assert not np.allclose(Oa['proprio'][:, 3:9], np.asarray(S['hand_pos'], np.float32).reshape(2, 6))   # 위치 잡음
    act = CC.still(2); act['torso'][:, 0] = 0.5
    C = a.act(act, S); assert not a.rejected.any() and np.allclose(C['torso'][:, 0], 0.5)
    for bad in ('nan', 'l2', 'posture'):
        x = act.copy()
        if bad == 'nan': x['hand_x'][0, 0, 0] = np.nan
        if bad == 'l2': x['l2'][0] = 6                                   # 5는 멈추기(A115)
        if bad == 'posture': x['posture'][0] = 3
        C = a.act(x, S); assert a.rejected.tolist() == [1, 0], bad
        assert C['torso'][0, 0] == 0 and C['stiff'][0].max() == 0 and C['tick'][0] == S['tick'][0]
        assert a.sense(S)['rejected'].tolist() == [1, 0]


def walk_env(seed=0, ticks=100):
    env = Env(seed=seed, n_agents=2, render=False, sound=False)
    try:
        obs = env.reset()
        for t in range(ticks):
            a = CC.still(2); a['torso'][:, 0] = 1.0; a['hand_x'][:] = [[0.3, 0.25, 0.0], [0.3, -0.25, 0.0]]; a['stiff'][:] = 1.0
            obs = env.step(a)
    finally:
        env.close()
    return obs


def test_c_example_walks_100_ticks_and_is_deterministic():
    o1 = walk_env(); o2 = walk_env()
    assert (o1['tick'] == 500).all() and not o1['rejected'].any()
    assert np.all(np.abs(o1['proprio'][:, 0] - 1.0) <= 0.1), o1['proprio'][:, 0]
    assert all(np.array_equal(o1[f], o2[f]) for f in CC.OBS.names if f != 'vision')


def test_dead_agent_slot_reports_dead_and_runner_continues():
    from origo.w_world.runner import Runner
    from origo.b_body import physiology as P
    w = World(seed=0, threads=2)
    for k in range(2): w.add_agent(3.0 * k, 0.0, 0.0)
    ring = CRing(2); stop = threading.Event(); seen = {}

    def c_loop():                                                   # 시험 안의 C: 관측마다 가만히로 답한다
        s = 0
        while not stop.is_set():
            if ring.ctr[OBS_SEQ] >= s:
                seen['last'] = ring.obs[s % RING].copy(); ring.act[s % RING] = CC.still(2); ring.ctr[ACT_SEQ] = s; s += 1
            else: time.sleep(1e-4)
    th = threading.Thread(target=c_loop, daemon=True); th.start()
    r = Runner(w, render=False, sound=False, fake={}, b_body=dict(seed=0, cring_args=ring.args()))
    try:
        for _ in range(20): r.control_tick()
        w.physio.T[0] = P.COLD_DEAD - 1.0
        for _ in range(300): r.control_tick()
        assert len(r.w.agents) == 1 and r.slots == [1], r.slots
        for _ in range(100): r.control_tick()
        o = seen['last']; assert o['body'][0, 7] == 0 and o['body'][1, 7] == 1, o['body']
        assert o['proprio'][0].max() == 0
    finally:
        stop.set(); ring.ctr[STOP] = 1; r.close(); th.join(5); ring.close()
