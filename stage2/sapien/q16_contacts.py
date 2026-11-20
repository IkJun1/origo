"""질문 16: P03 장면(dt 2 ms)에서 매 스텝 접촉을 읽는 비용. 기준: <= 0.05 ms/스텝.
(가) get_contacts() 호출만 (나) + 점마다 위치·법선·충격량을 꺼내 배열로. CPU용 배열 질의 API는 없다."""
import runpy
from common import *
sys.argv = ['p03_scene.py', '0.002', '0', '0.002']
g = runpy.run_path('p03_scene.py', run_name='p03')
px, control = g['px'], g['control']
ta = tb = 0.0; n = 0; npts = []
t = 0.0
for i in range(500):
    control(t); px.step(); t += 0.002
    t0 = time.perf_counter(); cs = px.get_contacts(); t1 = time.perf_counter()
    rows_ = [(p.position, p.normal, p.impulse) for c in cs for p in c.points]
    arr = np.array([np.concatenate(r) for r in rows_]) if rows_ else np.zeros((0, 9))
    t2 = time.perf_counter()
    ta += t1 - t0; tb += t2 - t0; n += 1; npts.append(len(rows_))
rows = [dict(method='get_contacts only', ms=ta / n * 1e3, points=float(np.mean(npts)), ok=bool(ta / n * 1e3 <= 0.05)),
        dict(method='get_contacts + points to array', ms=tb / n * 1e3, points=float(np.mean(npts)), ok=bool(tb / n * 1e3 <= 0.05))]
save('q16_contacts', rows, criteria='<=0.05 ms per step at dt 2 ms')
