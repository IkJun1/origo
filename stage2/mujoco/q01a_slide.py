"""질문 1a: 상자 미끄럼 튐. 기준: 튐 <= 1 mm, 멈춘 거리 v^2/(2 mu g)의 +-10%."""
from common import *
from scenes import *

rows = []
for var, fn in VARIANTS.items():
    for dt in DTS:
        opt, gd = fn(dt)
        for v in SLIDE_SPEEDS:
            m, d = load(f"""<mujoco><option timestep="{dt}" {opt}/><default><geom {gd}/></default><worldbody>
              <geom type="plane" size="0 0 1" friction="{MU}"/>
              <body pos="0 0 {BOX/2}"><freejoint/><geom type="box" size="{BOX/2} {BOX/2} {BOX/2}" density="{RHO}" friction="{MU}"/></body>
            </worldbody></mujoco>""")
            for _ in range(int(0.5 / dt)): mujoco.mj_step(m, d)
            z0, x0 = d.qpos[2], d.qpos[0]
            d.qvel[0] = v
            hop, tilt, t = 0.0, 0.0, 0.0
            while t < 3.0:
                mujoco.mj_step(m, d); t += dt
                hop = max(hop, d.qpos[2] - z0)
                tilt = max(tilt, 2 * np.arccos(min(1.0, abs(d.qpos[3]))))
                if np.linalg.norm(d.qvel[:3]) < 1e-3: break
            dist, ref = d.qpos[0] - x0, v * v / (2 * MU * G)
            rows.append(dict(variant=var, dt=dt, v=v, hop_mm=hop * 1e3, stop_m=dist, stop_ref_m=ref,
                             stop_err=dist / ref - 1, tilt_rad=tilt, rest_pen_mm=(BOX / 2 - z0) * 1e3,
                             nan=bool(np.isnan(d.qpos).any()),
                             ok=bool(hop <= 1e-3 and abs(dist / ref - 1) <= 0.10)))
save('q01a_slide', rows, criteria='hop<=1mm, stop within 10%')
