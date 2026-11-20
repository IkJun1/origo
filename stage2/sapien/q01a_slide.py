"""질문 1a: 상자 미끄럼 튐. 기준: 튐 <= 1 mm, 멈춘 거리 v^2/(2 mu g)의 +-10%."""
from common import *
from scenes import *

rows = []
for var, kw in VARIANTS.items():
    for dt in DTS:
        for v in SLIDE_SPEEDS:
            scene, px = make(dt, **kw)
            scene.add_ground(0, render=False, material=mat(MU))
            a, c = box(scene, [BOX / 2] * 3, [0, 0, BOX / 2], mat(MU), RHO)
            for _ in range(int(0.5 / dt)): px.step()
            z0, x0 = a.pose.p[2], a.pose.p[0]
            c.set_linear_velocity([v, 0, 0])
            hop, tilt, t = 0.0, 0.0, 0.0
            while t < 3.0:
                px.step(); t += dt
                p = a.pose
                hop = max(hop, p.p[2] - z0)
                tilt = max(tilt, 2 * np.arccos(min(1.0, abs(p.q[0]))))
                if np.linalg.norm(c.linear_velocity) < 1e-3: break
            dist, ref = a.pose.p[0] - x0, v * v / (2 * MU * G)
            rows.append(dict(variant=var, dt=dt, v=v, hop_mm=hop * 1e3, stop_m=dist, stop_ref_m=ref, stop_err=dist / ref - 1,
                             tilt_rad=tilt, rest_pen_mm=(BOX / 2 - z0) * 1e3, nan=bool(np.isnan(a.pose.p).any()),
                             ok=bool(hop <= 1e-3 and abs(dist / ref - 1) <= 0.10)))
save('q01a_slide', rows, criteria='hop<=1mm, stop within 10%')
