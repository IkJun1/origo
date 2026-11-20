"""질문 1c: 5단 쌓기 20초(잠들기 끔). 기준: 관통 <= 2 mm, 틈 <= 1 mm, 이동 <= 1e-5 m/s."""
from common import *
from scenes import *

rows = []
for var, fn in VARIANTS.items():
    for dt in DTS:
        opt, gd = fn(dt)
        bodies = ''.join(f'<body pos="0 0 {BOX/2 + i*BOX}"><freejoint/><geom type="box" size="{BOX/2} {BOX/2} {BOX/2}" density="{RHO}" friction="{MU}"/></body>' for i in range(5))
        m, d = load(f'<mujoco><option timestep="{dt}" {opt}/><default><geom {gd}/></default><worldbody><geom type="plane" size="0 0 1" friction="{MU}"/>{bodies}</worldbody></mujoco>')
        t0 = time.perf_counter()
        for _ in range(int(10.0 / dt)): mujoco.mj_step(m, d)
        p0 = d.qpos.reshape(5, 7)[:, :3].copy()
        for _ in range(int(10.0 / dt)): mujoco.mj_step(m, d)
        wall = time.perf_counter() - t0
        p = d.qpos.reshape(5, 7)[:, :3]
        z = p[:, 2]
        gaps = np.diff(np.concatenate([[-BOX / 2], z])) - BOX     # 이웃한 면 사이 간격(+틈, -관통)
        drift = np.linalg.norm(p - p0, axis=1).max() / 10.0
        rows.append(dict(variant=var, dt=dt, pen_mm=-gaps.min() * 1e3, gap_mm=gaps.max() * 1e3, drift_m_s=drift,
                         top_xy_mm=np.linalg.norm(p[4, :2]) * 1e3, rtf=20.0 / wall,
                         ok=bool(-gaps.min() <= 2e-3 and gaps.max() <= 1e-3 and drift <= 1e-5 and not np.isnan(z).any())))
save('q01c_stack', rows, criteria='pen<=2mm, gap<=1mm, drift<=1e-5')
