"""질문 1b: 15도 경사 기어감(잠들기 끔). 기준: 10초 평균 속도 <= 1e-5 m/s."""
from common import *
from scenes import *

rows = []
for var, kw in VARIANTS.items():
    for dt in DTS:
        scene, px = make(dt, gravity=(G * np.sin(INCLINE), 0, -G * np.cos(INCLINE)), **kw)
        scene.add_ground(0, render=False, material=mat(MU))
        a, c = box(scene, [BOX / 2] * 3, [0, 0, BOX / 2], mat(MU), RHO)
        for _ in range(int(1.0 / dt)): px.step()
        p0 = a.pose.p.copy()
        for _ in range(int(10.0 / dt)): px.step()
        creep = np.linalg.norm(a.pose.p - p0) / 10.0
        rows.append(dict(variant=var, dt=dt, creep_m_s=creep, sleeping=bool(c.is_sleeping), ok=bool(creep <= 1e-5)))
save('q01b_incline', rows, criteria='creep<=1e-5 m/s')
