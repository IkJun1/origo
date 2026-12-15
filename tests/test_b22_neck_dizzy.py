"""목 각속도 상한(A159)과 어지러움(A160), human-mind 후속 10. 기준은 돌리기 전에 적었다:
- 목: 고개 숙임 명령을 −0.6 → 1.2 rad로 바꾸면 제어 틱마다 실제 숙임이 NECK_W × 10 ms(0.136 rad) 넘게 움직이지 않고 14틱 안에 1.2에 닿는다.
  좌우도 같다(−1.3 → 1.3, 20틱). C 계약(Env)으로 숙임 1.2를 명령하면 6스텝 뒤 고유감각 gaze가 0.6 밑이고(튀지 않는다) 20스텝 뒤 1.2 ± 0.02다.
- 어지러움(몸 신호 10번째 칸): 처음 0. 고개를 좌우 끝에서 끝으로 한 번 휙 돌려도(149°) 0.1 이하. 고개를 좌우 ±1 rad, 1 Hz로 20초 흔들어도 0.1 이하.
  제자리에서 π rad/s로 20초 돌면 0.8 이상이고, 멈춘 뒤 16초(TAU_SPIN)에 멈출 때 값의 e⁻¹ ± 0.1배로 가라앉는다. 저장 → 복원 뒤에도 값이 같다."""
import numpy as np
from origo.w_world.world import World
from origo.i_interface import contract
from origo.b_body import physiology as P

STEP = contract.NECK_W * 0.01


def world(head_turn=False):
    w = World(seed=0, threads=2, head_turn=head_turn); w.add_agent(0, 0, 0)
    for _ in range(20): w.control_tick(contract.zero_row()[None])
    return w


def dizzy(w): return float(w.physio.signals()[0, 10])


def test_neck_speed_limit():
    w = world(head_turn=True); w.gaze[0] = -0.6; w.gaze_yaw[0] = -1.3
    for target, f, n in ((1.2, 'gaze', 14), (1.3, 'gaze_yaw', 20)):
        prev, path = float(getattr(w, f)[0]), []
        for _ in range(n):
            w.turn_head(target if f == 'gaze' else float(w.gaze[0]), target if f == 'gaze_yaw' else float(w.gaze_yaw[0]), 0)
            w.control_tick(contract.zero_row()[None]); path.append(float(getattr(w, f)[0]))
        assert np.max(np.abs(np.diff([prev] + path))) <= STEP + 1e-9, f
        assert abs(path[-1] - target) < 1e-9, (f, path[-1])


def test_neck_limit_through_c_contract():
    from origo.b_body.env import Env
    from origo.b_body import contract_c as CC
    gi = sum(m for name, m in CC.PROPRIO[:[p[0] for p in CC.PROPRIO].index('gaze')])
    env = Env(seed=1, n_agents=1, render=False, sound=False)
    try:
        env.reset(); g = []
        for _ in range(20): a = CC.still(1); a['gaze'] = 1.2; g.append(float(env.step(a)['proprio'][0, gi]))
        assert g[5] < 0.6 and abs(g[-1] - 1.2) < 0.02, np.round(g, 3)
    finally:
        env.close()


def test_dizziness_quick_turn_and_shaking_stay_low():
    w = world(head_turn=True); assert dizzy(w) == 0.0
    w.gaze_yaw[0] = -1.3
    for _ in range(30): w.turn_head(0.0, 1.3, 0); w.control_tick(contract.zero_row()[None])
    assert dizzy(w) <= 0.1, dizzy(w)
    w = world(head_turn=True); peak = 0.0
    for i in range(2000): w.turn_head(0.0, np.sin(2 * np.pi * i / 100), 0); w.control_tick(contract.zero_row()[None]); peak = max(peak, dizzy(w)) if i % 50 == 0 else peak
    assert peak <= 0.1, peak


def test_dizziness_spinning_builds_and_decays():
    w = world(); C = contract.zero_row()[None].copy(); C[0, 2] = np.pi
    for _ in range(2000): w.control_tick(C)
    d0 = dizzy(w); s0 = np.linalg.norm(w.physio.spin[0]); assert d0 >= 0.8, d0
    blob = w.save(); w2 = World.restore(blob, 2); assert np.array_equal(w2.physio.spin, w.physio.spin)
    for _ in range(int(P.TAU_SPIN * 100)): w.control_tick(contract.zero_row()[None])
    r = np.linalg.norm(w.physio.spin[0]) / s0; assert abs(r - np.exp(-1)) <= 0.1, r
