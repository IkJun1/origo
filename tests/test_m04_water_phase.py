"""M04 물(얼음·물·증기)·T02 잠열(A86). 기준은 돌리기 전에 적었다(장부 A):
- 20 °C 공기의 얼음 덩이(3 cm, 6분)가 녹는다: 녹는 동안 판 평균 온도가 녹는점(273.15 K)에 머문다(평탄부, ±0.01 K). 얼음 + 녹은 물 = 처음 질량(1e-9),
  녹은 물은 그 밑 지표수·흙으로 간다. 형상이 줄어든다(revision이 오른다). 녹는 빠르기 = (h_대류 + 4εσT³)·A·ΔT / L_f ±15%(B, 공중에 고정한 얼음).
- 응결: 포화의 2배 수증기를 넣은 공기 칸이 한 주기 뒤 포화(±1%)로 내려가고, 넘친 몫이 지표수가 되며, 그 칸 공기 온도가 잠열만큼 오른다
  (ΔT = L_v Δm / (ρ c_p V) ±5%, 응결 직후). 장부가 닫힌다.
- 얼기(A90): −10 °C 공기 밑 고인 물(5 cm, 1 m² 칸)이 5분 동안 언 얼음 = 대류·복사 + 얼음 층 전도 해석해
  L_f (m/h + m²/(2 ρ_i A k_i)) = A ΔT t ±1%. 다시 +10 °C면 1분에 h A ΔT t / L_f ±1%가 녹아 물로 돌아간다. 얼음 + 물 = 처음 질량(1e-9).
- 창 공기가 날씨 기온을 따른다: 날씨 −10 °C로 10초 뒤 바탕 공기 = 20 °C + (−30 K)(1 − e^(−10/900)) ±1e-6 K. 세계 공기 주기에서도 언다(바탕 −10 °C 5초 뒤 얼음 > 0, 장부·배열 맞음)."""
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


def _pond(w, kg=50.0):
    s = w.water.surf; s.add(2.5, 2.5, kg, ('external', 'world')); return s


def test_pond_freezes_by_stefan_and_thaws():
    from wsim.t_thermal.heat import H_CONV, SIGMA
    from wsim.t_thermal.phase import L_F, K_ICE
    w = World(seed=0, threads=2); s = _pond(w); m0 = s.mass(); air = w.air
    air.T[:] += 263.15 - air.T_bg; air.T_bg = air.T_out = 263.15
    for _ in range(600): w.phase.freeze(0.5)
    h = H_CONV + 4 * 0.97 * SIGMA * ((263.15 + 273.15) / 2) ** 3; a, b, c = 1 / (2 * 917.0 * K_ICE), 1 / h, -10.0 * 300.0 * L_F ** -1
    expect = (-b + np.sqrt(b * b - 4 * a * c)) / (2 * a)                         # 1 m² 칸: m은 kg/m²
    assert abs(s.ice_kg / expect - 1) <= 0.01, (s.ice_kg, expect)
    assert abs(s.mass() - m0) <= 1e-9 * m0 and s.ice_kg < m0
    ice0 = s.ice_kg; air.T[:] += 20.0; air.T_bg = air.T_out = 283.15
    for _ in range(120): w.phase.freeze(0.5)
    h = H_CONV + 4 * 0.97 * SIGMA * ((283.15 + 273.15) / 2) ** 3
    assert abs((ice0 - s.ice_kg) / (h * 10.0 * 60.0 / L_F) - 1) <= 0.01, (ice0 - s.ice_kg, h * 10.0 * 60.0 / L_F)
    assert abs(s.mass() - m0) <= 1e-9 * m0
    w.ledger.check_closed(); w.water.check()


def test_window_air_follows_weather_temperature():
    w = World(seed=0, threads=2); air = w.air; _pond(w)
    air.T_out = 263.15
    for _ in range(1000): w.control_tick()
    assert abs(air.T_bg - (293.15 - 30.0 * (1 - np.exp(-10.0 / 900.0)))) <= 1e-6, air.T_bg
    air.T[:] += 263.15 - air.T_bg; air.T_bg = 263.15
    for _ in range(500): w.control_tick()
    assert w.water.surf.ice_kg > 0
    w.ledger.check_closed(); w.water.check(); air.check()
