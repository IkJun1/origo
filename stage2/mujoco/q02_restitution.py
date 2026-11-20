"""질문 2: 반발계수. 기준: 목표 0.1, 0.05에서 실측 e <= 0.15, 목표 0.5에서 튄 높이 +-30%.
MuJoCo에는 반발계수가 없다. solref의 감쇠비 zeta = -ln e / sqrt(pi^2 + ln^2 e)로 옮긴다(스크립트)."""
from common import *
from scenes import *

rows = []
for dt in DTS:
    for e in E_TARGETS + [0.0]:
        zeta = 1.0 if e == 0 else -np.log(e) / np.sqrt(np.pi ** 2 + np.log(e) ** 2)
        tau = max(0.02, 2 * dt)
        m, d = load(f"""<mujoco><option timestep="{dt}"/><default><geom solref="{tau} {zeta}"/></default><worldbody>
          <geom type="plane" size="0 0 1"/>
          <body pos="0 0 {DROP_R + DROP_H}"><freejoint/><geom type="sphere" size="{DROP_R}" density="{RHO}"/></body>
        </worldbody></mujoco>""")
        hit, h1, maxpen = False, 0.0, 0.0
        for _ in range(int(2.0 / dt)):
            mujoco.mj_step(m, d)
            gap = d.qpos[2] - DROP_R
            maxpen = max(maxpen, -gap)
            if gap <= 0: hit = True
            elif hit: h1 = max(h1, gap)
            if hit and d.qvel[2] < 0 and gap > 0: break
        em = np.sqrt(h1 / DROP_H)
        rows.append(dict(dt=dt, e_target=e, zeta=zeta, tau=tau, e_measured=em, bounce_h_err=(h1 / (e * e * DROP_H) - 1) if e else 0.0, max_pen_mm=maxpen * 1e3,
                         ok=bool(em <= 0.15 if e < 0.15 else abs(h1 / (max(e, 1e-9) ** 2 * DROP_H) - 1) <= 0.30)))
save('q02_restitution', rows, criteria='e<=0.15 for targets 0.1/0.05; bounce height within 30% for 0.5')
