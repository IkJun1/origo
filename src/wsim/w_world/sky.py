"""해(O03)와 날씨(G01): 가상 시각·계절의 처방 값. 상태가 없다(같은 시드·같은 틱 → 같은 값). 시각(렌더 조명)과 식물 일조가 같은 `sun()`을 읽는다.
- 해 위치: pvlib `solarposition.get_solarposition`(NREL SPA numpy). 맑은 하늘 일사: pvlib `clearsky.haurwitz`, 구름은 Kasten–Czeplak(1 − 0.75 c^3.4),
  직달·산란 나눔은 pvlib `irradiance.erbs`(위임 결정 A70).
- 날씨: 계절·하루 주기 + 시드로 정한 매끄러운 잡음(값 잡음, 정수 시각 칸마다 splitmix64 해시). 기온·습도·바람·구름·비(눈).
  비는 장마 철에 잦다. 기온이 0 °C 밑이면 눈으로 표시한다.
- 잠재 증발량: Priestley–Taylor(α 1.26, 순복사 = 0.6 × 수평면 일사, 밤 0).
shortcut: 눈은 쌓이지 않고 비처럼 흙에 든다(적설 모형 없음). 번개는 집계 청크의 불만 붙인다(A87, 상세 물체에는 아직 떨어지지 않는다). 바람은 공기 격자를 밀지 않는다. 기온은 공기 격자 바깥 값에 넣지 않는다(식물·증발만 읽는다)."""
import numpy as np

LAT, LON = 37.5, 127.0                       # 온대 몬순(어림). 세계 +x = 동, +y = 북
START = np.datetime64('2027-04-01T00:00')   # 틱 0 = 현지(UTC+9) 4월 1일 9시(UTC로 둔다). 짧은 실험 장면이 낮에 있다
LOCAL0 = 9.0                                # 틱 0의 현지 시각(h)
CLIMATE = dict(t_mean=12.5, t_amp=13.5, t_day=5.0, t_noise=3.0, rain_scale=1.0, wet_base=0.22, wet_monsoon=0.30, rain_wet=15e-3, flash=0.05)
# 연평균 기온 °C, 연교차의 절반, 하루 교차의 절반, 날씨 잡음 표준편차 K, 비 배율, 비 오는 날 비율(평시·장마 더함), 비 오는 날 평균 비 m/일, 번개 세기 /km²/h (서울 어림, 미검증)
H = 3600.0
ADAPT, E_MIN, NIGHT = 1.24, 100.0, 0.02   # 렌더 노출(눈 순응 어림): 수평면 일사 E를 밝기 1.24로(지난 고정 조명의 수평면 값), E가 100 W/m²보다 어두우면 순응하지 않는다. 밤 바닥값


def _u(seed, stream, n):
    """정수 칸 n마다 [0, 1) 균등 값(splitmix64). 배열 가능."""
    with np.errstate(over='ignore'):
        z = (np.asarray(n, np.int64).astype(np.uint64) * np.uint64(0x9E3779B97F4A7C15) + np.uint64((seed * 1000003 + stream) & 0xFFFFFFFF) * np.uint64(0xD1B54A32D192ED03))
        z = (z ^ (z >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9); z = (z ^ (z >> np.uint64(27))) * np.uint64(0x94D049BB133111EB); z ^= z >> np.uint64(31)
    return (z >> np.uint64(11)).astype(np.float64) / 2.0 ** 53


def _gauss(seed, stream, n):
    u1 = _u(seed, stream, 2 * np.asarray(n, np.int64)); u2 = _u(seed, stream, 2 * np.asarray(n, np.int64) + 1)
    return np.sqrt(-2 * np.log(1 - u1)) * np.cos(2 * np.pi * u2)


def smooth(seed, stream, t, scale):
    """표준정규 값 잡음: 칸 scale(초)마다 값, 사이는 smoothstep으로 잇는다."""
    x = np.asarray(t, float) / scale; n = np.floor(x); f = x - n; f = f * f * (3 - 2 * f)
    return ((1 - f) * _gauss(seed, stream, n) + f * _gauss(seed, stream, n + 1)) / 0.8619       # 잇는 동안 줄어드는 분산을 되돌린다(√E[(1−s)²+s²])


class Sky:
    def __init__(self, seed=0, climate=None, rate=1.0):
        self.seed = int(seed); self.c = dict(CLIMATE, **(climate or {})); self.rate = float(rate)

    # ---- 시각 ----
    def seconds(self, tick):
        """틱 → 생활 시각(초): 물리 시간 × 생활 시계 배율(A140). 하루·계절·날씨가 이 시각을 따른다."""
        return np.asarray(tick, np.int64) * 0.002 * self.rate

    def doy_hour(self, t):
        """(연중 날 0~365, 현지 시각 0~24 h). 틱 0 = 4월 1일(연중 90일) 9시."""
        t = np.asarray(t, float) + LOCAL0 * H; return (90.0 + t / 86400.0) % 365.0, (t / H) % 24.0

    # ---- 해(O03) ----
    def sun(self, tick):
        """틱 하나 또는 배열 → dict(dir 해 쪽 단위 벡터(세계), elev rad, ghi·dni·dhi W/m², cloud 0~1). 같은 틱 → 같은 값."""
        out = self.sun_at(np.atleast_1d(self.seconds(tick)))
        return {k: v[0] for k, v in out.items()} if np.ndim(tick) == 0 else out

    def sun_at(self, t):
        """생활 시각 배열 t(초) → sun()과 같은 dict(배열)."""
        import pandas as pd, pvlib
        times = pd.DatetimeIndex(START + (t * 1000).astype('timedelta64[ms]'), tz='UTC')
        sp = pvlib.solarposition.get_solarposition(times, LAT, LON, method='nrel_numpy')
        zen = sp['apparent_zenith'].to_numpy(); az = np.radians(sp['azimuth'].to_numpy()); el = np.radians(90.0 - zen)
        c = self.weather_at(t)['cloud']
        ghi = pvlib.clearsky.haurwitz(pd.Series(zen, index=times))['ghi'].to_numpy() * (1 - 0.75 * c ** 3.4)
        sp_ = pvlib.irradiance.erbs(ghi, zen, times); dni = np.nan_to_num(sp_['dni'].to_numpy()); dhi = np.nan_to_num(sp_['dhi'].to_numpy())
        d = np.stack([np.sin(az) * np.cos(el), np.cos(az) * np.cos(el), np.sin(el)], -1)
        return dict(dir=d, elev=el, ghi=ghi, dni=dni, dhi=dhi, cloud=c)

    # ---- 날씨(G01) ----
    def weather_at(self, t):
        """모의 시각 t(초, 배열 가능) → dict(T K, rh 0~1, wind m/s, wind_dir rad, cloud, rain m/s, snow bool)."""
        c, s = self.c, self.seed; t = np.asarray(t, float); doy, hr = self.doy_hour(t)
        season = np.cos(2 * np.pi * (doy - 200.0) / 365.0)                                      # 7월 20일께 가장 덥다
        p_wet = c['wet_base'] + c['wet_monsoon'] * np.exp(-((doy - 195.0) / 25.0) ** 2)        # 장마(7월)
        wet_n = smooth(s, 1, t, 1.2 * 86400); thr = _ndtri(1 - p_wet); wet = wet_n > thr
        strength = np.clip(wet_n - thr, 0, None)                                                # 문턱 넘은 정도
        cloud = np.clip(0.35 + 0.25 * smooth(s, 2, t, 0.5 * 86400) + 0.6 * np.minimum(strength, 1), 0, 1)
        diurnal = c['t_day'] * (1 - 0.6 * cloud) * np.cos(2 * np.pi * (hr - 15.0) / 24.0)
        T = 273.15 + c['t_mean'] + c['t_amp'] * season + diurnal + c['t_noise'] * smooth(s, 3, t, 3 * 86400)
        burst = np.exp(0.8 * smooth(s, 4, t, 3 * H) - 0.32)                                     # 평균 1인 시간 변동
        rain = np.where(wet, c['rain_scale'] * c['rain_wet'] / 86400.0 * (1 + 2 * strength) / (1 + 2 * _E_STRENGTH) * burst, 0.0)
        rh = np.clip(0.62 + 0.3 * np.minimum(strength, 1) + 0.1 * wet - 0.15 * np.cos(2 * np.pi * (hr - 15.0) / 24.0) * (1 - cloud), 0.15, 1.0)
        wind = 2.5 * np.exp(0.45 * smooth(s, 5, t, 0.5 * 86400)); wdir = np.pi * smooth(s, 6, t, 2 * 86400)
        light = np.where(wet & (strength > 0.5), c['flash'] * np.clip((T - 288.15) / 10.0, 0, 1) * np.clip(strength - 0.5, 0, 2), 0.0)   # 번개 /km²/h: 센 비 + 따뜻함(대류, A87)
        return dict(T=T, rh=rh, wind=wind, wind_dir=wdir, cloud=cloud, rain=rain, snow=wet & (T < 273.15), lightning=light)

    def pet(self, T, ghi):
        """Priestley–Taylor 잠재 증발량(m/s 물 깊이)."""
        Tc = np.asarray(T, float) - 273.15; es = 0.6108 * np.exp(17.27 * Tc / (Tc + 237.3)); delta = 4098 * es / (Tc + 237.3) ** 2
        Rn = 0.6 * np.maximum(ghi, 0.0); return 1.26 * delta / (delta + 0.066) * Rn / 2.45e6 / 1000.0

    def hour(self, tick):
        """틱 tick에서 끝나는 한 시간의 대표 값(가운데 시각): 날씨 + 해 + PET. 식물·흙이 한 시간 스텝에 쓴다."""
        t = self.seconds(int(tick)) - H / 2
        w = {k: float(v) for k, v in self.weather_at(t).items()}; s = {k: v[0] for k, v in self.sun_at(np.atleast_1d(t)).items()}
        w.update(sun=s, pet=float(self.pet(w['T'], s['ghi']))); return w

    def light(self, tick):
        """렌더 조명(O03): 해 쪽 평행광 세기와 하늘 산란광. 식물이 받는 값과 같은 sun()에서 나온다(방향, 직달·산란 비).
        평행광 = 직달(DNI) × k, 주변광 = 산란(DHI) × k + 밤하늘 바닥값, k = ADAPT / max(수평면 일사, E_MIN)(눈 순응: 낮은 맑든 흐리든 비슷하게 밝고 밤은 어둡다)."""
        s = self.sun(tick); k = ADAPT / max(float(s['ghi']), E_MIN)
        return dict(dir=np.asarray(s['dir'], float), sun=float(k * s['dni']) if s['elev'] > 0 else 0.0, sky=float(k * s['dhi'] + NIGHT), elev=float(s['elev']))

    def hours(self, ticks):
        """여러 한 시간의 대표 값(hour와 같은 값, 한 번의 배열 계산). 빨리감기가 하루치를 미리 구한다."""
        t = self.seconds(np.asarray(ticks, np.int64)) - H / 2
        W = self.weather_at(t); S = self.sun_at(t); P = self.pet(W['T'], S['ghi'])
        return [dict({k: float(v[i]) for k, v in W.items()}, sun={k: (v[i] if k == 'dir' else v[i]) for k, v in S.items()}, pet=float(P[i])) for i in range(len(ticks))]

    def state(self): return dict(seed=self.seed, c=dict(self.c), rate=self.rate)


def _ndtri(p):
    from scipy.special import ndtri
    return ndtri(p)


_E_STRENGTH = 0.65          # 비 오는 칸의 문턱 넘은 정도 평균(표준정규, 비 오는 비율 0.22~0.52에서 0.57~0.82): 비 오는 날 평균 비가 rain_wet 어림이 되게
