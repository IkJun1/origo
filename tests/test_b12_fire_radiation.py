"""불 복사가 체온에 닿는다(BP3 보충, A118). 기준은 돌리기 전에 적었다:
- 화덕 불 둘레에 선 개체(날씨 0 °C, 창 공기는 처음 20 °C에서 15분 시상수로 따라간다): 불에서 1 m 개체가 받는 복사(60초 평균)는 10 W를 넘고, 2 m 개체의 4배 ± 10%(점 광원 1/r²).
- 불과 개체 사이에 벽(화강암 판)이 있으면 받는 복사는 늘 0이다.
- 60초 뒤 1 m 개체의 체온은 벽 뒤 개체보다 (받은 복사 에너지 차 / 몸 열용량)의 절반 넘게 높다.
- 장부가 닫힌다."""
import numpy as np
from origo.w_world.world import World
from origo.experiments import exp05
from origo.b_body import physiology

FLAT0 = dict(t_mean=0.0, t_amp=0.0, t_day=0.0, t_noise=0.0, rain_scale=0.0)


def test_fire_radiation_warms_body_inverse_square_and_wall_blocks():
    w = World(seed=0, threads=2, climate=FLAT0, air=dict(half=16.0, height=8.0))
    w.add_object('granite', 'box', [0.3, 0.3, 0.02], [0, 0, 0.02], static=True)
    fuel, _ = exp05.hearth(w, np.zeros(2), th=0.03, side=True, z0=0.04)
    near = w.add_agent(1.0, 0.0, np.pi); far = w.add_agent(-2.0, 0.0, 0.0); hid = w.add_agent(0.0, 1.5, -np.pi / 2)
    w.add_object('granite', 'box', [0.6, 0.03, 1.0], [0.0, 0.75, 1.0], static=True)        # 벽: 불과 hid 사이
    for _ in range(50): w.control_tick()
    assert exp05.ignite(w, fuel[:2]) is not None
    T0 = w.physio.T.copy(); Q = []
    for i in range(60):
        for _ in range(100): w.control_tick()
        Q.append(w.physio.q_rad.copy())
    Q = np.array(Q); P = Q.mean(0)
    assert P[near] > 10.0, P
    assert abs(P[near] / P[far] / 4.0 - 1) < 0.10, P
    assert (Q[:, hid] == 0).all(), Q[:, hid]
    dT = (w.physio.T - T0); want = (P[near] - P[hid]) * 60.0 / physiology.C_BODY
    assert dT[near] - dT[hid] > 0.5 * want, (dT, want)
    w.ledger.check_closed()
