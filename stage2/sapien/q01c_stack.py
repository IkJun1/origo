"""질문 1c: 5단 쌓기 20초(잠들기 끔). 기준: 관통 <= 2 mm, 틈 <= 1 mm, 이동 <= 1e-5 m/s."""
from common import *
from scenes import *

rows = []
for var, kw in VARIANTS.items():
    for dt in DTS:
        scene, px = make(dt, **kw)
        scene.add_ground(0, render=False, material=mat(MU))
        acts = [box(scene, [BOX / 2] * 3, [0, 0, BOX / 2 + i * BOX], mat(MU), RHO)[0] for i in range(5)]
        t0 = time.perf_counter()
        for _ in range(int(10.0 / dt)): px.step()
        p0 = np.array([a.pose.p for a in acts])
        for _ in range(int(10.0 / dt)): px.step()
        wall = time.perf_counter() - t0
        p = np.array([a.pose.p for a in acts])
        z = p[:, 2]
        gaps = np.diff(np.concatenate([[-BOX / 2], z])) - BOX
        drift = np.linalg.norm(p - p0, axis=1).max() / 10.0
        rows.append(dict(variant=var, dt=dt, pen_mm=-gaps.min() * 1e3, gap_mm=gaps.max() * 1e3, drift_m_s=drift,
                         top_xy_mm=np.linalg.norm(p[4, :2]) * 1e3, rtf=20.0 / wall,
                         ok=bool(-gaps.min() <= 2e-3 and gaps.max() <= 1e-3 and drift <= 1e-5 and not np.isnan(z).any())))
save('q01c_stack', rows, criteria='pen<=2mm, gap<=1mm, drift<=1e-5')
