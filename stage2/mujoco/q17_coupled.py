"""질문 17: 결합 장면. 매 스텝 접촉에서 마찰 일 -> 열(물체 온도, 화강암 790 J/kg·K)을 계산하고 접촉 기록을 배열로 남긴다.
(가) 1a의 상자 2 m/s 미끄럼: 열 합 = 운동 에너지 감소 +-10%(B). (나) 정지한 상자 1초: 열 0(D). 미끄럼 속도는 스텝 전후 평균(legacy 함정: 끝 속도만 쓰면 10~24% 어긋남)."""
from common import *
from scenes import *

CP = 790.0


def scene(dt, variant):
    opt, gd = VARIANTS[variant](dt)
    return load(f"""<mujoco><option timestep="{dt}" {opt}/><default><geom {gd}/></default><worldbody>
      <geom type="plane" size="0 0 1" friction="{MU}"/>
      <body pos="0 0 {BOX/2}"><freejoint/><geom type="box" size="{BOX/2} {BOX/2} {BOX/2}" density="{RHO}" friction="{MU}"/></body>
    </worldbody></mujoco>""")


def slip_at(m, d, p):
    v6 = np.zeros(6); mujoco.mj_objectVelocity(m, d, mujoco.mjtObj.mjOBJ_BODY, 1, v6, 0)
    w, v = v6[:3], v6[3:]
    return v + np.cross(w, p - d.xipos[1])


rows = []
for variant in ['default', 'stiff_ell100']:
    for dt in [0.005, 0.002, 0.001]:
        for v0 in [2.0, 0.0]:
            m, d = scene(dt, variant)
            for _ in range(int(0.5 / dt)): mujoco.mj_step(m, d)
            d.qvel[0] = v0
            mass = m.body_mass[1]
            KE0 = 0.5 * mass * v0 ** 2
            heat, log, t_rec, t = 0.0, [], 0.0, 0.0
            pre = {}
            while t < 1.5:
                # 스텝 전 접촉점의 미끄럼 속도
                vb = {i: slip_at(m, d, d.contact.pos[i].copy()) for i in range(d.ncon)}
                mujoco.mj_step(m, d); t += dt
                ta = time.perf_counter()
                for i in range(d.ncon):
                    f6 = np.zeros(6); mujoco.mj_contactForce(m, d, i, f6)
                    fr = d.contact.frame[i].reshape(3, 3)
                    F = f6[:3] @ fr                                  # 접촉 좌표 -> 세계(법선, 접선1, 접선2)
                    Fn = (F @ fr[0]) * fr[0]; Ft = F - Fn
                    va = slip_at(m, d, d.contact.pos[i].copy()); vavg = 0.5 * (va + vb.get(i, va))
                    vt = vavg - (vavg @ fr[0]) * fr[0]
                    heat += abs(Ft @ vt) * dt
                log.append((t, d.ncon))
                t_rec += time.perf_counter() - ta
            KE1 = 0.5 * mass * float(d.qvel[:3] @ d.qvel[:3])
            dKE = KE0 - KE1
            rows.append(dict(variant=variant, dt=dt, v0=v0, KE_loss_J=dKE, heat_J=heat, ratio=heat / dKE if dKE > 1e-9 else None, dT_K=heat / (mass * CP),
                             ms_heat_and_record_per_step=t_rec / (t / dt) * 1e3,
                             ok=bool((abs(heat / dKE - 1) <= 0.10) if v0 > 0 else (heat <= 1e-6))))
save('q17_coupled', rows, criteria='heat = KE loss +-10% while sliding; heat <= 1e-6 J at rest')
