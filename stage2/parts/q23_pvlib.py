"""질문 23(6.1절 O03): pvlib 해 위치. 기준: NREL SPA 보고서(Reda & Andreas 2004, NREL/TP-560-34302) 시험 사례의 천정각 50.11162°, 방위각 194.34024°와
<= 0.0006°. 같은 입력에서 비트 동일. 호출 비용을 잰다. 보고서 값은 사전 지식이다(이번에 원문을 다시 열지 않았다)."""
from common import *
import pandas as pd, pvlib

t = pd.DatetimeIndex([pd.Timestamp('2003-10-17 12:30:30', tz='Etc/GMT+7')])
kw = dict(latitude=39.742476, longitude=-105.1786, altitude=1830.14, pressure=820 * 100, temperature=11, delta_t=67, method='nrel_numpy')
a = pvlib.solarposition.get_solarposition(t, **kw); b = pvlib.solarposition.get_solarposition(t, **kw)
zen, az = float(a['apparent_zenith'].iloc[0]), float(a['azimuth'].iloc[0])
t0 = time.perf_counter(); n = 0
while time.perf_counter() - t0 < 1.0:
    pvlib.solarposition.get_solarposition(t, **kw); n += 1
rows = [dict(zenith=zen, azimuth=az, zenith_err_deg=zen - 50.11162, azimuth_err_deg=az - 194.34024, bitwise_repeat=bool(a.equals(b)),
             ms_per_call=1e3 / n, pvlib=pvlib.__version__,
             ok=bool(abs(zen - 50.11162) <= 6e-4 and abs(az - 194.34024) <= 6e-4 and a.equals(b)))]
save('q23_pvlib', rows)
