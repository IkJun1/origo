"""피로(BM5)·부상(BP5·BM6). 기준은 돌리기 전에 적었다:
- 피로: 한 팔로 500 W(구동기 상한)를 30초 쓰면 그 팔 상한이 40~60%로 준다. 쉬면 반감 30초 ±20%로 돌아오고 3분이면 95% 넘게 돌아온다.
  다른 팔은 그대로다. 상한이 50%인 손에 앞먹임 300 N을 주면 실제로 건 힘이 150 N ±1%다.
- 둔기: 같은 돌을 더 높이서 몸통에 떨어뜨리면 더 다친다. 아픔 신호가 0보다 크다. 다친 팔(부상 0.4)의 손 힘 상한이 1 − (0.4 − 0.1)/0.9 = 67% ±1%다(멍 0.1까지는 힘이 그대로: BP5 구현 때 더함).
- 날·끝: 끝이 뾰족한 돌(약 0.4 kg)이 8 m/s로 몸통을 찌르면 날 부상 s와 출혈률 BLEED × s²(A156: 깊을수록 큰 혈관, 상대 1e-9)이 생기고, 잃은 피는 출혈률 × 5분(±2%)에서 멎는다(A155 뒤: 낫기 시상수로 다시 차는 몫을 뺀 값). 몸통 부상 + 잃은 피 ≥ 1이면 죽는다.
- 화상(Henriques): 손바닥이 60 °C에 닿으면 10초 안에 손 부상 1, 44 °C 이하는 한 시간에도 0.
- 낫기: 부상 0.6이 사흘 뒤 0.6/e ±2%."""
import numpy as np
from origo.w_world.world import World
from origo.i_interface import contract
from origo.b_body import physiology as P


def one(rate=1.0):
    w = World(seed=0, threads=2, physio_rate=rate); w.add_agent(0.0, 0.0, 0.0); return w, w.physio


def frac(p, h): return 0.5 + 0.5 * getattr(p, f'Wp{h}')[0] / P.WP_MAX


def test_fatigue_drops_and_recovers():
    w, p = one(); w.air.T[:] = P.K0 + 28
    for _ in range(30): p.wk0[0] = 500.0; p.step(1.0)
    c30 = frac(p, 0); assert 0.4 <= c30 <= 0.6 and frac(p, 1) == 1.0, (c30, frac(p, 1))
    for _ in range(30): p.step(1.0)
    rec = (frac(p, 0) - c30) / (1 - c30); assert abs(rec / 0.5 - 1) <= 0.2, rec
    for _ in range(150): p.step(1.0)
    assert frac(p, 0) >= 0.95
    assert p.sig[0, 4] < 0.1


def hand_force(w, ff):
    C = contract.zero_row()[None].copy(); C[0, 23:25] = 0.0; C[0, 25:28] = ff            # 왼손 앞먹임만(강성 0)
    w.control_tick(C); return np.linalg.norm(w.core.hand_forces()[0, 0])


def test_capped_hand_force():
    w, p = one(); p.Wp0[0] = 0.0; p.step(1.0)                                            # 상한 50%
    assert abs(hand_force(w, [0, 0, -300.0]) / (300.0 * frac(p, 0)) - 1) <= 0.01           # 1초 쉬는 사이 W'가 조금 돌아온다(51%)
    p.Wp0[0] = P.WP_MAX; p.inj0[0] = 0.4; p.step(1.0)
    inj = 0.4 * np.exp(-1 / P.HEAL_TAU); assert abs(hand_force(w, [0, 0, -300.0]) / (300.0 * (1 - (inj - P.BRUISE) / (1 - P.BRUISE))) - 1) <= 0.01


def drop_on_torso(h):
    w, p = one(); X = w.core.poses64(np.array([w.agents[0]['torso']], np.uint32))[0]
    w.add_object('granite', 'box', [0.04] * 3, [X[0], X[1], X[2] + 0.68 + 0.04 + h], sleep_allowed=False)
    C = contract.zero_row()[None]
    for _ in range(int((np.sqrt(2 * h / 9.81) + 0.5) / 0.01)): w.control_tick(C)
    return p


def test_blunt_injury_grows_with_drop_height():
    lo, hi = drop_on_torso(1.0), drop_on_torso(2.0)                                     # 1.4 kg 돌(0.3 m는 가벼운 닿음 문턱 밑)
    tot = lambda p: p.inj_t[0] + p.bruise_t[0]                                         # 둘 다 멍(BRUISE_T 밑, A154): 멍도 아픔이다
    assert 0 < tot(lo) < tot(hi), (tot(lo), tot(hi), lo.log, hi.log)
    hi.step(1.0); assert hi.sig[0, 5] > 0


def test_stab_bleeds_then_clots_and_kills_when_deep():
    w, p = one(); X = w.core.poses64(np.array([w.agents[0]['torso']], np.uint32))[0]
    pts = np.array([[0, 0, 0], [-0.04, -0.04, 0.12], [0.04, -0.04, 0.12], [0, 0.05, 0.12]], float)   # 끝이 아래인 뾰족한 돌(약 0.4 kg, 찌르는 팔 무게 대신)
    kn = w.add_object('flint', 'hull', pts, [X[0], X[1], X[2] + 1.0])
    tb, kb = w.agents[0]['torso'], w.objects[kn]['body']
    row = np.zeros(30); row[2], row[3] = kb, tb; row[4:7] = X[:3] + [0, 0, 0.68]; row[7:10] = [0, 0, -1.0]; row[10] = 8.0   # 칼날이 위에서 몸통으로(법선 a → b)
    p.consume(row[None])
    assert p.log and p.log[-1][3] == 'sharp' and p.bleed[0] > 0, p.log
    b0 = p.bleed[0]; s = p.log[-1][5]; assert abs(b0 / (P.BLEED * s * s) - 1) <= 1e-9, (b0, s)
    w.air.T[:] = P.K0 + 28
    for _ in range(3600): p.step(1.0)
    k = 1 / P.CLOT_TAU - 1 / P.HEAL_TAU; want = b0 * np.exp(-3600 / P.HEAL_TAU) * (1 - np.exp(-3600 * k)) / k   # 잃은 피 = 출혈률 × 5분, 낫기로 다시 차는 몫을 뺀다(A155)
    assert abs(p.blood[0] / want - 1) <= 0.02, (p.blood[0], want)
    p.inj_t[0] = 1.0 - p.blood[0]; p.step(1.0); assert p.dead[0]


def burn(T_c, seconds):
    w, p = one(); w.air.T[:] = P.K0 + 28
    t = np.zeros((1, contract.bs.TOUCH_CELLS, 3), np.float32); t[0, 48:52, 0] = 10.0; t[0, 48:52, 2] = 10.0 * (P.K0 + T_c)   # 왼손 손바닥 칸, 힘 10 N
    for _ in range(seconds): w.last_touch = t; p.step(1.0)
    return p.inj0[0]


def test_burns_follow_henriques():
    assert burn(60.0, 10) >= 1.0
    assert burn(44.0, 3600) == 0.0


def test_healing_time_constant():
    w, p = one(); p.inj1[0] = 0.6; w.air.T[:] = P.K0 + 28
    for _ in range(3 * 24): w.last_touch = None; p.step(3600.0)
    assert abs(p.inj1[0] / (0.6 / np.e) - 1) <= 0.02, p.inj1[0]
