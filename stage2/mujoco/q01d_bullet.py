"""질문 1d: 10 m/s 지름 2 cm 구와 2 cm 판. 기준: 통과 0, 순간 관통 <= 5 mm, 20 ms 이내. 시작 위상 5개의 최악값."""
from common import *
from scenes import *

rows = []
for spec, stiff in [(False, False), (True, False), (False, True), (True, True)]:
    for dt in DTS + [0.0005]:
        gd = f'solref="{2*dt} 1"' if stiff else ''
        flag = 'speculative="enable"' if spec else ''
        worst = dict(max_pen_mm=0.0, time_in_ms=0.0, through=False)
        for x0 in bullet_starts(dt):
            m, d = load(f"""<mujoco><option timestep="{dt}" gravity="0 0 0"><flag {flag}/></option><default><geom {gd}/></default><worldbody>
              <geom type="box" pos="{PLATE_T/2} 0 0" size="{PLATE_T/2} 0.5 0.5"/>
              <body pos="{x0} 0 0"><freejoint/><geom type="sphere" size="{BULLET_R}" density="{RHO}"/></body>
            </worldbody></mujoco>""")
            d.qvel[0] = BULLET_V
            maxpen, t_in, t = 0.0, 0.0, 0.0
            while t < 0.3:
                mujoco.mj_step(m, d); t += dt
                pen = d.qpos[0] + BULLET_R            # 판 앞면(x=0)을 넘은 깊이
                if pen > 1e-3: t_in += dt             # 정지 관통 허용(1 mm)을 넘는 동안만 순간 관통으로 센다
                maxpen = max(maxpen, pen)
            worst = dict(max_pen_mm=max(worst['max_pen_mm'], maxpen * 1e3), time_in_ms=max(worst['time_in_ms'], t_in * 1e3),
                         through=worst['through'] or bool(d.qpos[0] > PLATE_T))
        rows.append(dict(speculative=spec, stiff=stiff, dt=dt, **worst,
                         ok=bool(not worst['through'] and worst['max_pen_mm'] <= 5 and worst['time_in_ms'] <= 20 + 1e-6)))
save('q01d_bullet', rows, criteria='no tunneling, pen<=5mm, <=20ms, worst of 5 start phases')
