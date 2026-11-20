"""질문 16: P03 장면(dt 2 ms)에서 매 스텝 모든 접촉(쌍, 점, 법선, 법선력)을 읽는 비용. 기준: <= 0.05 ms/스텝(4배속 스텝 예산의 10%).
(가) 배열 슬라이스(법선력 = efc_force[efc_address], 타원 원뿔의 첫 행) (나) 접촉마다 mj_contactForce를 Python에서 부름."""
import runpy
from common import *
sys.argv = ['p03_scene.py', '0.002', '0', '0.002']
g = runpy.run_path('p03_scene.py', run_name='p03')
m, d, control = g['m'], g['d'], g['control']
ta = tb = 0.0; n = 0; nc = []
for i in range(500):
    control(d.time); mujoco.mj_step(m, d)
    t0 = time.perf_counter()
    k = d.ncon; c = d.contact
    arr = (np.array(c.geom[:k]), np.array(c.pos[:k]), np.array(c.frame[:k, :3]), d.efc_force[c.efc_address[:k]].copy())
    t1 = time.perf_counter()
    f6 = np.zeros(6); fs = np.empty(k)
    for j in range(k): mujoco.mj_contactForce(m, d, j, f6); fs[j] = f6[0]
    t2 = time.perf_counter()
    ta += t1 - t0; tb += t2 - t1; n += 1; nc.append(k)
rows = [dict(method='array slice', ms=ta / n * 1e3, contacts=float(np.mean(nc)), ok=bool(ta / n * 1e3 <= 0.05)),
        dict(method='python loop mj_contactForce', ms=tb / n * 1e3, contacts=float(np.mean(nc)), ok=bool(tb / n * 1e3 <= 0.05)),
        dict(method='check: same normal force', max_abs_diff=float(np.abs(arr[3] - fs).max()))]
save('q16_contacts', rows, criteria='<=0.05 ms per step at dt 2 ms')
