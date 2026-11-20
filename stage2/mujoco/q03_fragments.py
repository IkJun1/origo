"""질문 3: 3 mm~2 cm 조각 60개 더미(잠들기 끔). 기준: 2초 평균 이동 <= 1e-5 m/s, 관통 <= 1 mm, 바닥 통과 0."""
from common import *
from scenes import *

rows = []
fr = fragments()
for var, slp in [('default', 0), ('elliptic10', 0), ('stiff_ell100', 0), ('stiff_ell10_noslip', 0), ('default', 1), ('stiff_ell100', 1)]:
    for dt in DTS + [0.0005]:
        opt, gd = VARIANTS[var](dt)
        walls = ''.join(f'<geom type="box" size="{h[0]} {h[1]} {h[2]}" pos="{p[0]} {p[1]} {p[2]}" friction="{MU}"/>' for h, p in pit_walls())
        bodies = ''.join(f'<body pos="{p[0]} {p[1]} {p[2]}"><freejoint/><geom type="box" size="{h[0]} {h[1]} {h[2]}" density="{RHO}" friction="{MU}"/></body>' for h, p in fr)
        m, d = load(f'<mujoco><option timestep="{dt}" {opt}><flag sleep="{"enable" if slp else "disable"}"/></option><default><geom {gd}/></default><worldbody><geom type="plane" size="0 0 1" friction="{MU}"/>{walls}{bodies}</worldbody></mujoco>')
        t0 = time.perf_counter()
        try:
            for _ in range(int(2.0 / dt)): mujoco.mj_step(m, d)
            p0 = d.qpos.reshape(-1, 7)[:, :3].copy()
            pen = 0.0
            for _ in range(int(2.0 / dt)):
                mujoco.mj_step(m, d)
                if d.ncon: pen = max(pen, -d.contact.dist.min())
        except Exception as ex:
            rows.append(dict(variant=var, sleep=slp, dt=dt, error=str(ex)[:100], ok=False)); continue
        wall = time.perf_counter() - t0
        if slp:   # 잠든 섬은 접촉을 건너뛰므로, 잠들기를 끄고 접촉을 다시 계산해 정지 관통을 잰다
            m.opt.enableflags &= ~int(mujoco.mjtEnableBit.mjENBL_SLEEP); mujoco.mj_forward(m, d)
            pen = max(pen, -d.contact.dist.min()) if d.ncon else pen
        p = d.qpos.reshape(-1, 7)[:, :3]
        drift = np.linalg.norm(p - p0, axis=1) / 2.0
        nan = bool(np.isnan(p).any())
        rows.append(dict(variant=var, sleep=slp, asleep=int(m.nbody - 1 - d.nbody_awake + 1) if slp else 0, dt=dt, drift_max_m_s=drift.max(), drift_median_m_s=np.median(drift), n_over=int((drift > 1e-5).sum()), over_Lmax_mm=max([2e3 * fr[i][0][0] for i in np.nonzero(drift > 1e-5)[0]], default=0.0),
                         pen_mm=pen * 1e3, below_floor=int((p[:, 2] < -1e-3).sum()), spread_m=float(np.abs(p[:, :2]).max()), ncon=int(d.ncon), nan=nan, rtf=4.0 / wall,
                         ok=bool(not nan and drift.max() <= 1e-5 and pen <= 1e-3 and (p[:, 2] >= -1e-3).all())))
save('q03_fragments', rows, criteria='drift<=1e-5 m/s all, pen<=1mm, none below floor')
