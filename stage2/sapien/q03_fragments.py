"""질문 3: 3 mm~2 cm 조각 60개 더미(잠들기 끔). 기준: 2초 평균 이동 <= 1e-5 m/s, 관통 <= 1 mm, 바닥 통과 0."""
from common import *
from scenes import *

rows = []
fr = fragments()
for var, kw in {'default': {}, 'offset1mm': dict(contact_offset=0.001), 'offset1mm_iters20': dict(contact_offset=0.001, pos_iters=20), 'offset1mm_pgs': dict(contact_offset=0.001, tgs=False), 'offset1mm_nopcm': dict(contact_offset=0.001, pcm=False), 'offset1mm_sleep': dict(contact_offset=0.001, sleep=0.005), 'offset1mm_depen': dict(contact_offset=0.001, vel_iters=4), 'offset1mm_depen_sleep': dict(contact_offset=0.001, vel_iters=4, sleep=0.005)}.items():
    for dt in DTS + [0.0005]:
        scene, px = make(dt, **kw)
        scene.add_ground(0, render=False, material=mat(MU))
        for h, q in pit_walls(): box(scene, h, q, mat(MU), RHO, static=True)
        ac = [box(scene, h, p, mat(MU), RHO) for h, p in fr]
        acts = [a for a, c in ac]
        if 'depen' in var:
            for a, c in ac: c.set_max_depenetration_velocity(0.2)
        t0 = time.perf_counter()
        for _ in range(int(2.0 / dt)): px.step()
        p0 = np.array([a.pose.p for a in acts])
        pen = 0.0
        for i in range(int(2.0 / dt)):
            px.step()
            if i % 10 == 0:
                for c in px.get_contacts():
                    for pt in c.points: pen = max(pen, -pt.separation)
        wall = time.perf_counter() - t0
        p = np.array([a.pose.p for a in acts])
        drift = np.linalg.norm(p - p0, axis=1) / 2.0
        nan = bool(np.isnan(p).any())
        rows.append(dict(variant=var, sleep=int('sleep' in var), asleep=sum(c.is_sleeping for a, c in ac), dt=dt, drift_max_m_s=drift.max(), drift_median_m_s=np.median(drift), n_over=int((drift > 1e-5).sum()), over_Lmax_mm=max([2e3 * fr[i][0][0] for i in np.nonzero(drift > 1e-5)[0]], default=0.0),
                         pen_mm=pen * 1e3, below_floor=int((p[:, 2] < -1e-3).sum()), spread_m=float(np.abs(p[:, :2]).max()), nan=nan, rtf=4.0 / wall,
                         ok=bool(not nan and drift.max() <= 1e-5 and pen <= 1e-3 and (p[:, 2] >= -1e-3).all())))
save('q03_fragments', rows, criteria='drift<=1e-5 m/s all, pen<=1mm, none below floor')
