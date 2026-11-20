"""질문 2: 반발계수. 기준: 목표 0.1, 0.05에서 실측 e <= 0.15, 목표 0.5에서 튄 높이 +-30%."""
from common import *
from scenes import *

rows = []
for bounce in [2.0, 0.2]:
    for dt in DTS:
        for e in E_TARGETS:
            scene, px = make(dt, bounce=bounce)
            scene.add_ground(0, render=False, material=mat(MU, e))
            a, c = sphere(scene, DROP_R, [0, 0, DROP_R + DROP_H], mat(MU, e), RHO)
            hit, h1, maxpen = False, 0.0, 0.0
            for _ in range(int(2.0 / dt)):
                px.step()
                gap = a.pose.p[2] - DROP_R
                maxpen = max(maxpen, -gap)
                if c.linear_velocity[2] > 0: hit = True
                if hit: h1 = max(h1, gap)
                if hit and c.linear_velocity[2] < 0: break
            em = np.sqrt(max(h1, 0) / DROP_H)
            rows.append(dict(bounce_threshold=bounce, dt=dt, e_target=e, e_measured=em, bounce_h_err=h1 / (e * e * DROP_H) - 1, max_pen_mm=maxpen * 1e3,
                             ok=bool(em <= 0.15 if e < 0.15 else abs(h1 / (e * e * DROP_H) - 1) <= 0.30)))
save('q02_restitution', rows, criteria='e<=0.15 for targets 0.1/0.05; bounce height within 30% for 0.5')
