"""숨참·다리 피로·잃은 피(A155)와 부딪친 몸 쪽 질량(A154), human-mind 후속 6·7. 기준은 돌리기 전에 적었다:
- 숨참(몸 안 신호 8번): 평지에서 1 m/s로 150초(시상수 30초의 5배) 걸으면 앞 114 W / P_MAX(834 W) × (1 − e⁻⁵), 뒷걸음은 그 2배, 둘 다 ±5 %.
  1 m/s 걷기는 다리 W'를 줄이지 않는다(피로 신호 < 0.01).
- 다리 W': 앞으로 8 m/s 명령(상한 5)을 60초 주면 W'가 시상수 W'최대 / (2 m/s × 252 J/m) = 40초로 줄어 피로 신호 1 − e^(−1.5) = 0.78 ± 0.05,
  마지막 2초 속도 CS + 2 e^(−1.5) = 3.45 m/s ±5 %. 다 지친 뒤(W' = 0) 405초(Skiba 쉼 시상수) 서 있으면 W' = 최대 × (1 − 1/e) ±2 %.
- 잃은 피(9번): 0.5면 신호 0.5(1초 낫기만큼 덜), 아픔 0, 상한 그대로(5 m/s). 0.8이면 걷기 상한(1.4 m/s), 의식 있음. 0.92면 의식을 잃고 살아 있다. 몸통 부상 0.1을 더하면 죽는다.
- A154: 1.3 t 화강암 상자(움직이는 물체)에 1.5 m/s로 걸어 들어가면 몸통 부상은 0보다 크고 ½ × (60·1281/1341 kg) × 1.6² / 240 J = 0.31 이하, 산다
  (몸을 무한 질량으로 보던 옛 코드는 E = ½ × 1281 × v²라 부상 6 넘게 죽는다). 1.0 m/s로 들어가면 E ≈ 29 J(0.12)라 멍이다: 멍 > 0, 몸통 부상 0, 아픔 > 0."""
import numpy as np
import pytest
from origo.w_world.world import World
from origo.b_body import physiology as P
from origo.i_interface import body_spec as bs


def flat(n=1):
    w = World(seed=0, threads=2, heights=np.zeros((257, 257)))
    for k in range(n): w.add_agent(0.0, 20.0 * k, 0.0)
    r = np.zeros((n, 31), np.float32); r[:, 9] = r[:, 13] = 1
    return w, r


def test_exertion_by_direction():
    w, r = flat(2); r[0, 0] = 1.0; r[1, 0] = -1.0
    for _ in range(15000): w.control_tick(r)
    s = w.physio.sig; want = 114.0 / P.P_MAX * (1 - np.exp(-5))
    assert abs(s[0, 8] / want - 1) <= 0.05 and abs(s[1, 8] / (2 * want) - 1) <= 0.05, (s[:, 8], want)
    assert s[0, 4] < 0.01 and s[1, 4] < 0.01, s[:, 4]


def test_leg_fatigue_caps_running_and_recovers():
    w, r = flat(); r[0, 0] = 8.0; t = w.agents[0]['torso']; p = w.physio
    for _ in range(5800): w.control_tick(r)
    x0 = w.core.poses64(np.array([t], np.uint32))[0, 0]
    for _ in range(200): w.control_tick(r)
    v = (w.core.poses64(np.array([t], np.uint32))[0, 0] - x0) / 2.0
    assert abs(p.sig[0, 4] - (1 - np.exp(-1.5))) <= 0.05, p.sig[0, 4]
    assert abs(v / (P.CS + 2 * np.exp(-1.5)) - 1) <= 0.05, v
    r[0, 0] = 0.0
    for _ in range(300): w.control_tick(r)                                 # 멈춘다
    p.Wl[0] = 0.0
    for _ in range(405): p.step(1.0)
    assert abs(p.Wl[0] / (P.WL_MAX * (1 - np.exp(-1))) - 1) <= 0.02, p.Wl[0] / P.WL_MAX


def test_blood_loss_signal_and_effects():
    w, r = flat(); p = w.physio
    p.blood[0] = 0.5; p.step(1.0)
    assert p.sig[0, 9] == pytest.approx(0.5 * np.exp(-1 / P.HEAL_TAU)) and p.sig[0, 5] == 0 and p.cap()[0] == pytest.approx(bs.RUN) and not p.out[0]
    p.blood[0] = 0.8; p.step(1.0); assert p.cap()[0] == bs.WALK and p.sig[0, 6] == 1 and not p.out[0]
    p.blood[0] = 0.92; p.step(1.0); assert p.out[0] and not p.dead[0] and p.sig[0, 7] == 1
    p.inj_t[0] = 0.1; p.step(1.0); assert p.dead[0]


@pytest.mark.parametrize('v', [1.0, 1.5])
def test_walking_into_heavy_boulder_bruises_not_kills(v):
    w, r = flat(); r[0, 0] = v
    o = w.add_object('granite', 'box', [0.39, 0.39, 0.39], [2.5, 0.0, 0.392])
    m = float(w.ledger[('object', o)]); assert 1200 < m < 1400, m
    for _ in range(400): w.control_tick(r)
    p = w.physio; hurt = p.inj_t[0] + p.bruise_t[0]; mu = 1 / (1 / P.MASS + 1 / m)
    assert 0 < hurt <= 0.5 * mu * 1.6 ** 2 / 240.0 and not p.dead[0], (hurt, p.log)
    if v == 1.0: p.step(1.0); assert p.inj_t[0] == 0 and p.bruise_t[0] > 0 and p.sig[0, 5] > 0, (p.inj_t, p.bruise_t, p.log)
