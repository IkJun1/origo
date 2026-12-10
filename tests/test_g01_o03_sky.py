"""G01 날씨·O03 해(위임 결정 A70). 기준은 돌리기 전에 적었다:
- 같은 시드는 1년 시간별 날씨(기온·습도·바람·구름·비)가 비트 같고, 다른 시드는 다르다. 계절 주기(10년 기후값): 7월 평균 기온 − 1월 평균 ≥ 15 K,
  7월 비 > 4월 비. 비 오는 시간 비율 0.1~0.6, 한 해 비 500~2,000 mm(온대 몬순 어림). 한 해만 보면 4월이 7월보다 비가 많은 해도 있다(날씨).
- pvlib 확인: 위도 37.5°의 남중 고도가 춘분·추분 90 − φ, 하지 90 − φ + 23.44°, 동지 90 − φ − 23.44°에 ±0.5°. 해가 지면 일사 0, 맑은 한여름 낮 일사 700~1,100 W/m².
- 같은 시각에 같은 조도: 렌더 조명(Sky.light)과 식물이 받는 일사(Sky.sun)가 같은 값에서 나온다(렌더는 눈 순응 노출만 곱한다). 개체 눈 영상이 낮(12시)에 밤(0시)보다 3배 넘게 밝다."""
import numpy as np
from origo.w_world.sky import Sky, LAT, ADAPT, E_MIN, NIGHT, LOCAL0
from origo.w_world.world import World
from origo.w_world.runner import Runner

YEAR = np.arange(0, 365 * 86400, 3600.0)


def test_same_seed_same_weather_and_seasons():
    a, b, c = Sky(3).weather_at(YEAR), Sky(3).weather_at(YEAR), Sky(4).weather_at(YEAR)
    for k in ('T', 'rh', 'wind', 'cloud', 'rain'):
        assert a[k].tobytes() == b[k].tobytes() and a[k].tobytes() != c[k].tobytes()
    t = np.arange(0, 10 * 365 * 86400, 3600.0); a = Sky(3).weather_at(t); doy, _ = Sky(3).doy_hour(t)
    jan, apr, jul = (doy < 31), (doy >= 90) & (doy < 120), (doy >= 181) & (doy < 212)
    assert a['T'][jul].mean() - a['T'][jan].mean() >= 15
    assert a['rain'][jul].sum() > a['rain'][apr].sum()
    wet = (a['rain'] > 0).mean(); mm = a['rain'].sum() * 3600 * 1000 / 10
    assert 0.1 <= wet <= 0.6 and 500 <= mm <= 2000, (wet, mm)
    assert np.all(a['snow'] <= (a['T'] < 273.15))


def test_pvlib_noon_elevation_and_irradiance():
    s = Sky(0)
    def noon(doy):
        t = ((doy - 90) * 86400 + (np.arange(10 * 60, 15 * 60) / 60 - LOCAL0) * 3600) / 0.002
        return s.sun(t.astype(np.int64))
    for doy, decl in ((265, 0.0), (172, 23.44), (355, -23.44)):
        r = noon(doy); assert abs(np.degrees(r['elev'].max()) - (90 - LAT + decl)) <= 0.5
    night = s.sun(int((15 * 3600) / 0.002)); assert night['elev'] < 0 and night['ghi'] == 0 and night['dni'] == 0
    clear = Sky(0, dict(wet_base=0.0, wet_monsoon=0.0)); g = clear.sun(np.array([int(((172 - 90) * 86400 + 3 * 3600) / 0.002)]))['ghi'][0]
    assert 700 <= g <= 1100, g


def test_render_light_is_the_plant_light():
    s = Sky(0)
    for tick in (0, 1_800_000 * 3, 1_800_000 * 13):
        L, S = s.light(tick), s.sun(tick); k = ADAPT / max(S['ghi'], E_MIN)
        assert np.array_equal(L['dir'], S['dir']) and L['sky'] == k * S['dhi'] + NIGHT and L['sun'] == (k * S['dni'] if S['elev'] > 0 else 0.0)
    w = World(seed=0, threads=2); hour = 1_800_000
    assert w.hour_wx(hour)['sun']['ghi'] == s.sun(hour // 2)['ghi']             # 식물은 그 시간 가운데의 sun()을 읽는다


def eye_brightness(hours):
    w = World(seed=0, threads=2)
    if hours: w.fast_forward(hours)
    w.add_agent(0, 0, 0)
    for _ in range(20): w.control_tick()
    r = Runner(w, render=True, sound=False, b_procs=False, fake=None)
    try:
        for _ in range(8): r.control_tick()
        r.run(0.0); return float(r.bus.latest(0).astype(float).mean())
    finally:
        r.close()


def test_eye_sees_day_and_night():
    day, night = eye_brightness(3), eye_brightness(15)                         # 틱 0 = 9시: 12시와 0시
    assert day > 3 * night, (day, night)
