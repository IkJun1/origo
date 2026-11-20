"""질문 17: MuJoCo 쪽 q17_coupled.py와 같은 장면. 마찰 일 = |접선 충격량 . 미끄럼 속도(스텝 전후 평균)|."""
from common import *
from scenes import *

CP = 790.0
rows = []
for var, kw in {'default': {}, 'pgs': dict(tgs=False)}.items():
    for dt in [0.005, 0.002, 0.001]:
        for v0 in [2.0, 0.0]:
            scene, px = make(dt, **kw)
            scene.add_ground(0, render=False, material=mat(MU))
            a, c = box(scene, [BOX / 2] * 3, [0, 0, BOX / 2], mat(MU), RHO)
            for _ in range(int(0.5 / dt)): px.step()
            c.set_linear_velocity([v0, 0, 0])
            mass = c.mass; KE0 = 0.5 * mass * v0 ** 2
            heat, heat_est, jt_max, t, t_rec = 0.0, 0.0, 0.0, 0.0, 0.0

            def slip(pp):
                cm = np.array((a.pose * c.cmass_local_pose).p, float)
                return np.array(c.linear_velocity, float) + np.cross(np.array(c.angular_velocity, float), pp - cm)
            while t < 1.5:
                vb = np.array(c.linear_velocity, float); wb = np.array(c.angular_velocity, float); cmb = np.array((a.pose * c.cmass_local_pose).p, float)
                px.step(); t += dt
                ta = time.perf_counter()
                for cc in px.get_contacts():
                    for pt in cc.points:
                        pp = np.array(pt.position, float); n = np.array(pt.normal, float); J = np.array(pt.impulse, float)
                        Jt = J - (J @ n) * n
                        v_before = vb + np.cross(wb, pp - cmb); vavg = 0.5 * (slip(pp) + v_before)
                        vt = vavg - (vavg @ n) * n
                        heat += abs(Jt @ vt); jt_max = max(jt_max, float(np.linalg.norm(Jt)))
                        heat_est += MU * abs(float(J @ n)) * float(np.linalg.norm(vt))   # 우회: 쿨롱 가정으로 마찰 충격량 추정(보고된 충격량에 접선 성분이 없다)
                t_rec += time.perf_counter() - ta
            KE1 = 0.5 * mass * float(np.dot(c.linear_velocity, c.linear_velocity)); dKE = KE0 - KE1
            rows.append(dict(variant=var, dt=dt, v0=v0, KE_loss_J=dKE, heat_J=heat, max_tangential_impulse=jt_max, heat_coulomb_estimate_J=heat_est,
                             ratio_estimate=heat_est / dKE if dKE > 1e-9 else None, ratio=heat / dKE if dKE > 1e-9 else None, dT_K=heat / (mass * CP),
                             ms_heat_and_record_per_step=t_rec / (t / dt) * 1e3,
                             ok=bool((abs(heat / dKE - 1) <= 0.10) if v0 > 0 else (heat <= 1e-6))))
save('q17_coupled', rows, criteria='heat = KE loss +-10% while sliding; heat <= 1e-6 J at rest')
