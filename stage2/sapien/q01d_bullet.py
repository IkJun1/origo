"""질문 1d: 10 m/s 지름 2 cm 구와 2 cm 판. 기준: 통과 0, 순간 관통 <= 5 mm, 20 ms 이내. 시작 위상 5개의 최악값."""
from common import *
from scenes import *

rows = []
for ccd, big in [(False, False), (True, False), (False, True)]:
    for dt in DTS + [0.0005]:
        worst = dict(max_pen_mm=0.0, time_in_ms=0.0, through=False)
        for x0 in bullet_starts(dt):
            scene, px = make(dt, gravity=(0, 0, 0), ccd=ccd, contact_offset=(BULLET_V * dt / 2 + 0.005) if big else 0.01)
            box(scene, [PLATE_T / 2, 0.5, 0.5], [PLATE_T / 2, 0, 0], mat(MU), RHO, static=True)
            a, c = sphere(scene, BULLET_R, [x0, 0, 0], mat(MU), RHO)
            c.set_linear_velocity([BULLET_V, 0, 0])
            maxpen, t_in, t = 0.0, 0.0, 0.0
            while t < 0.3:
                px.step(); t += dt
                pen = a.pose.p[0] + BULLET_R
                if pen > 1e-3: t_in += dt     # 정지 관통 허용(1 mm)을 넘는 동안만 순간 관통으로 센다
                maxpen = max(maxpen, pen)
            worst = dict(max_pen_mm=max(worst['max_pen_mm'], maxpen * 1e3), time_in_ms=max(worst['time_in_ms'], t_in * 1e3),
                         through=worst['through'] or bool(a.pose.p[0] > PLATE_T))
        rows.append(dict(ccd=ccd, offset_v_dt=big, dt=dt, **worst,
                         ok=bool(not worst['through'] and worst['max_pen_mm'] <= 5 and worst['time_in_ms'] <= 20 + 1e-6)))
save('q01d_bullet', rows, criteria='no tunneling, pen<=5mm, <=20ms, worst of 5 start phases')
