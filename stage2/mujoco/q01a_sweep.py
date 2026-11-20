"""질문 1a 보충: 튐을 줄이는 접촉 설정이 있는지(시간 상수 tau, dt, 적분기, IPC). 3.5 m/s."""
from common import *
from scenes import *

def run(dt, tau=0.02, extra='', flags='', v=3.5):
    m, d = load(f"""<mujoco><option timestep="{dt}" {extra}><flag {flags}/></option><default><geom solref="{tau} 1"/></default><worldbody>
      <geom type="plane" size="0 0 1" friction="{MU}"/>
      <body pos="0 0 {BOX/2}"><freejoint/><geom type="box" size="{BOX/2} {BOX/2} {BOX/2}" density="{RHO}" friction="{MU}"/></body>
    </worldbody></mujoco>""")
    for _ in range(int(0.5 / dt)): mujoco.mj_step(m, d)
    z0 = d.qpos[2]; d.qvel[0] = v; hop = 0; t = 0
    while t < 3:
        mujoco.mj_step(m, d); t += dt; hop = max(hop, d.qpos[2] - z0)
        if np.linalg.norm(d.qvel[:3]) < 1e-3: break
    return dict(hop_mm=hop * 1e3, rest_pen_mm=(BOX / 2 - z0) * 1e3, ok=bool(hop <= 1e-3))

rows = [dict(dt=dt, tau=tau, cfg='euler', **run(dt, tau)) for dt in [0.005, 0.002, 0.001, 0.0005] for tau in [0.02, 0.05, 0.1]]
for dt in DTS:
    rows.append(dict(dt=dt, tau=0.02, cfg='discrete', **run(dt, extra='integrator="discrete"')))
    rows.append(dict(dt=dt, tau=0.02, cfg='discrete+ipc', **run(dt, extra='integrator="discrete"', flags='ipc="enable"')))
for cfg, extra in [('implicitfast', 'integrator="implicitfast"'), ('PGS', 'solver="PGS"'), ('CG', 'solver="CG"')]:
    rows.append(dict(dt=0.002, tau=0.02, cfg=cfg, **run(0.002, extra=extra)))
save('q01a_sweep', rows, criteria='hop<=1mm at 3.5 m/s')
