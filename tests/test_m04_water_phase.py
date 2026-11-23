"""M04 물(얼음·물·증기)·T02 잠열(A86). 기준은 돌리기 전에 적었다(장부 A):
- 20 °C 공기의 얼음 덩이(3 cm, 6분)가 녹는다: 녹는 동안 판 평균 온도가 녹는점(273.15 K)에 머문다(평탄부, ±0.01 K). 얼음 + 녹은 물 = 처음 질량(1e-9),
  녹은 물은 그 밑 지표수·흙으로 간다. 형상이 줄어든다(revision이 오른다). 녹는 빠르기 = (h_대류 + 4εσT³)·A·ΔT / L_f ±15%(B, 공중에 고정한 얼음).
- 응결: 포화의 2배 수증기를 넣은 공기 칸이 한 주기 뒤 포화(±1%)로 내려가고, 넘친 몫이 지표수가 되며, 그 칸 공기 온도가 잠열만큼 오른다
  (ΔT = L_v Δm / (ρ c_p V) ±5%, 응결 직후). 장부가 닫힌다."""
import numpy as np
from wsim.w_world.world import World
from wsim.t_thermal.phase import e_sat, R_V, L_V
from wsim.t_thermal.heat import grid


def test_ice_melts_on_a_plateau():
    w = World(seed=0, threads=2)
    o = w.add_object('ice', 'box', [0.015, 0.015, 0.015], [2.0, 2.0, 0.0155]); m0 = w.ledger[('object', o)]; rev0 = w.geom.get(o)['rev']
    Ts = []; melt0 = None
    for i in range(360 * 100):                                                    # 6분(제어 틱 10 ms)
        w.control_tick()
        hb = w.heat.bodies.get(o)
        if hb is not None and w.objects[o]["body"] is not None and i % 500 == 0: Ts.append(float(np.sum(grid(np.array([hb.L]))[0][0] / hb.L * hb.T)))
    m = w.ledger[('object', o)] if w.objects[o]['body'] is not None else 0.0
    assert m < m0 and abs(max(Ts) - 273.15) <= 0.01 and min(Ts) >= 273.15 - 0.01, (m, m0, max(Ts), min(Ts))
    assert w.geom.get(o)['rev'] > rev0
    w.ledger.check_closed(); w.water.check()


def test_melt_rate_matches_surface_heat_flow():
    from wsim.t_thermal.heat import H_CONV, SIGMA
    w = World(seed=0, threads=2); o = w.add_object('ice', 'box', [0.015] * 3, [2.0, 2.0, 0.5], static=True); m0 = w.ledger[('object', o)]
    for _ in range(6000): w.control_tick()
    h = H_CONV + 4 * 0.97 * SIGMA * ((293.15 + 273.15) / 2) ** 3; expect = h * 0.0054 * 20.0 * 60.0 / 3.34e5
    assert abs((m0 - w.ledger[('object', o)]) / expect - 1) <= 0.15, (m0 - w.ledger[('object', o)], expect)


def test_condensation_to_saturation_with_latent_heat():
    w = World(seed=0, threads=2); air = w.air; c = (32, 32, 2)
    sat = e_sat(air.T[c]) / (R_V * air.T[c]) * air.V; add = 2 * sat - air.f['vapor'][c]
    w.ledger.transfer(('external', 'world'), air.account('vapor'), float(add)); air.f['vapor'][c] += add
    T0 = air.T[c]; s0 = w.ledger[('water', 'surface')]
    got = w.phase.condense(); dm = 2 * sat - (e_sat(air.T[c]) / (R_V * air.T[c]) * air.V)
    assert abs(air.f['vapor'][c] / sat - 1) <= 0.01
    assert abs((air.T[c] - T0) / (L_V * got / (1.2 * 1005.0 * air.V)) - 1) <= 0.05
    assert abs(w.ledger[('water', 'surface')] - s0 - got) <= 1e-9 * got and got > 0
    w.ledger.check_closed(); w.water.check(); air.check()

