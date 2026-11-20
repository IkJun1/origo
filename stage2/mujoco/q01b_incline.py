"""질문 1b: 15도 경사 기어감(잠들기 끔). 기준: 10초 평균 속도 <= 1e-5 m/s."""
from common import *
from scenes import *

rows = []
gx, gz = G * np.sin(INCLINE), -G * np.cos(INCLINE)   # 평면을 기울이는 대신 중력을 기울인다
for var, fn in VARIANTS.items():
    for dt in DTS:
        opt, gd = fn(dt)
        m, d = load(f"""<mujoco><option timestep="{dt}" gravity="{gx} 0 {gz}" {opt}/><default><geom {gd}/></default><worldbody>
          <geom type="plane" size="0 0 1" friction="{MU}"/>
          <body pos="0 0 {BOX/2}"><freejoint/><geom type="box" size="{BOX/2} {BOX/2} {BOX/2}" density="{RHO}" friction="{MU}"/></body>
        </worldbody></mujoco>""")
        for _ in range(int(1.0 / dt)): mujoco.mj_step(m, d)
        p0 = d.qpos[:3].copy()
        for _ in range(int(10.0 / dt)): mujoco.mj_step(m, d)
        creep = np.linalg.norm(d.qpos[:3] - p0) / 10.0
        rows.append(dict(variant=var, dt=dt, creep_m_s=creep, ok=bool(creep <= 1e-5)))
save('q01b_incline', rows, criteria='creep<=1e-5 m/s')
