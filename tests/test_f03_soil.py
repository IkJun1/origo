"""F03 토양 수분 버킷(REQUIREMENTS 3.2). 기준은 돌리기 전에 적었다:
- 물 수지(A): 비 → 침투·유출(열린 경계)·배수(지하수)·증발(공기 증기)·식물 흡수를 거치는 동안 장부가 닫히고(1e-9),
  흙 배열 합 = ('water', 'soil'), 공기 증기 배열 = ('air', 'vapor'), 음수 0.
- 침투 초과 유출: 투수 능력(13 mm/h)보다 약한 비(5 mm/h)는 고인 물을 만들지 않고, 센 비(50 mm/h)는 고인 물이 생겨 경사로 흘러 나간다.
- 증발: 포장 용수량 위로 젖은 흙의 증발 속도 = 잠재 증발량 ±10%(B). 마르면서 흙 수분이 줄고 위조점 아래로는 증발하지 않는다.
- 배수: 포장 용수량을 넘는 물은 하루 시간 상수로 지하수로 빠진다(하루 뒤 넘는 몫이 e⁻¹ ±10%).
- 식물 흡수는 위조점 위의 물만 준다."""
import types
import numpy as np
from origo.f_fluids.water import SurfaceWater
from origo.f_fluids.soil import Soil, PET
from origo.f_fluids.air import Air
from origo.m_matter.ledger import Ledger


def plot(slope=0.05, n=20):
    led = Ledger(); led.open(('external', 'world'), 0.0)
    w = types.SimpleNamespace(ledger=led)
    w.air = Air(w, center=(n / 2, n / 2), half=n / 2, height=4.0, z0=-2.0)
    z = np.tile(slope * (n - np.arange(n)), (n, 1))                       # +x로 내려가는 경사, 열린 경계
    s = SurfaceWater(led, z, 1.0, (0.0, 0.0)); soil = Soil(w, s); led.initial = led.total()
    return w, s, soil


def set_soil(w, soil, depth):
    """처음 흙 수분을 바꾼다(장부도 바깥 계정과 맞춘다: 장면 만들기)."""
    d = depth * soil.S.size * soil.A * 1000.0 - soil.mass(); soil.S[:] = depth
    if d > 0: w.ledger.transfer(('external', 'world'), soil.ACCOUNT, d)
    else: w.ledger.transfer(soil.ACCOUNT, ('external', 'world'), -d)


def advance(s, soil, seconds, dt=1.0):
    out = 0.0
    for _ in range(int(round(seconds / dt))):
        soil.step(dt)
        s.step(dt); out += s.outflow                                       # 부분 스텝은 지표수 모형이 CFL로 나눈다
    return out


def check(w, s, soil):
    led = w.ledger
    assert abs(led.total() - led.initial) <= 1e-9 * max(abs(led.initial), 1.0)
    assert abs(led[s.ACCOUNT] - s.mass()) <= 1e-9 * max(led[s.ACCOUNT], 1.0)
    soil.check(); w.air.check(); assert s.h.min() >= 0


def test_f03_light_rain_infiltrates_heavy_rain_runs_off():
    w, s, soil = plot(); set_soil(w, soil, soil.wp * soil.depth)
    soil.rain = 5e-3 / 3600; advance(s, soil, 600)
    assert s.box is None or s.mass() == 0.0                               # 약한 비: 고인 물 없음
    soil.rain = 50e-3 / 3600; out = advance(s, soil, 1800)
    assert s.mass() > 0 and out > 0                                        # 센 비: 고인 물이 생겨 흘러 나간다
    check(w, s, soil)


def test_f03_evaporation_drainage_and_uptake_close_the_budget():
    w, s, soil = plot(); led = w.ledger
    set_soil(w, soil, soil.por * soil.depth)                               # 포화
    over0 = (soil.por - soil.fc) * soil.depth
    v0 = led[('air', 'vapor')]; S0 = soil.mass()
    advance(s, soil, 86400, dt=60.0)                                       # 하루
    over1 = float(np.mean(soil.S)) - soil.fc * soil.depth
    # 하루 동안 증발(PET × 하루)도 넘는 몫을 줄인다: 배수만의 몫은 over0 e⁻¹ 근처
    assert abs((over1 + PET * 86400) / (over0 * np.exp(-1)) - 1) <= 0.10, (over1, over0)
    rate = (led[('air', 'vapor')] - v0) / (86400 * s.h.size * soil.A * 1000.0)
    assert abs(rate / PET - 1) <= 0.10, rate / PET                          # 젖은 흙은 잠재 증발량만큼
    assert led[soil.GROUND] > 0
    prev = soil.S.mean()
    for _ in range(20):                                                    # 200일 가뭄: 줄기만 하고 위조점 아래로 가지 않는다
        advance(s, soil, 10 * 86400, dt=600.0); assert soil.S.mean() <= prev; prev = soil.S.mean()
    assert soil.S.min() >= soil.wp * soil.depth - 1e-12 and soil.S.max() <= soil.wp * soil.depth + 0.02 * soil.depth
    check(w, s, soil)


def test_f03_plant_uptake_only_above_wilting_point():
    w, s, soil = plot(); w.ledger.open(('plant', 0), 0.0)
    avail = (0.2 - soil.wp) * soil.depth * soil.A * 1000.0                 # 처음 θ = 0.2
    got = soil.take(5.5, 5.5, 1000.0, ('plant', 0))
    assert abs(got - avail) <= 1e-9 * avail and soil.take(5.5, 5.5, 1.0, ('plant', 0)) == 0.0
    assert abs(w.ledger[('plant', 0)] - got) <= 1e-12
    check(w, s, soil)
