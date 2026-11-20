"""질문 5: 평평한 높이장(격자 0.15 m) 위의 반지름 0.5 m 철구.
기준: 정지 구의 10초 평균 이동 <= 1e-5 m/s, 1 m/s로 구르는 구의 높이 흔들림 <= 1 mm.
보충: 10 m/s로 떨어지는 지름 2 cm 구가 높이장을 통과하는가(speculative는 높이장에 적용되지 않는다고 문서에 있다)."""
from common import *
from scenes import *

N, CELL, R = 65, 0.15, 0.5
half = (N - 1) * CELL / 2


def scene(dt, body, opt='', gd=''):
    m, d = load(f"""<mujoco><option timestep="{dt}" {opt}><flag speculative="enable"/></option><default><geom {gd}/></default>
      <asset><hfield name="h" nrow="{N}" ncol="{N}" size="{half} {half} 1 0.5"/></asset><worldbody>
      <geom type="hfield" hfield="h" friction="{MU}"/>{body}</worldbody></mujoco>""")
    m.hfield_data[:] = 0.0   # 평평. 윗면 z = 0
    return m, d


rows = []
for dt in DTS + [0.0005]:
    ball = f'<body pos="0.07 0.04 {R}"><freejoint/><geom type="sphere" size="{R}" density="{STEEL}" friction="{MU}"/></body>'
    m, d = scene(dt, ball)
    for _ in range(int(1.0 / dt)): mujoco.mj_step(m, d)
    p0 = d.qpos[:3].copy()
    for _ in range(int(10.0 / dt)): mujoco.mj_step(m, d)
    drift = np.linalg.norm(d.qpos[:3] - p0) / 10
    m, d = scene(dt, ball)
    for _ in range(int(1.0 / dt)): mujoco.mj_step(m, d)
    z0 = d.qpos[2]; d.qvel[0] = 1.0; d.qvel[4] = 1.0 / R     # 미끄러짐 없이 구르는 초기 조건
    zs = []
    for _ in range(int(3.0 / dt)):
        mujoco.mj_step(m, d); zs.append(d.qpos[2] - z0)
    wob = float(np.abs(zs).max())
    rows.append(dict(test='steel_ball', dt=dt, drift_m_s=drift, rest_pen_mm=(R - p0[2]) * 1e3, roll_wobble_mm=wob * 1e3, roll_dist_m=d.qpos[0] - 0.07,
                     y_dev_mm=(d.qpos[1] - 0.04) * 1e3, ok=bool(drift <= 1e-5 and wob <= 1e-3)))
    # 보충: 작은 구 낙하
    for stiff in [False, True]:
        worst = 0.0
        for k in range(5):
            m, d = scene(dt, f'<body pos="0.07 0.04 {0.2 + k * BULLET_V * dt / 5}"><freejoint/><geom type="sphere" size="{BULLET_R}" density="{RHO}"/></body>', 'gravity="0 0 0"', f'solref="{2*dt} 1"' if stiff else '')
            d.qvel[2] = -BULLET_V
            zmin = 1.0
            for _ in range(int(0.3 / dt)):
                mujoco.mj_step(m, d); zmin = min(zmin, d.qpos[2] - BULLET_R)
            worst = min(worst, zmin)
        rows.append(dict(test='small_fast_drop', stiff=stiff, dt=dt, max_pen_mm=-worst * 1e3, through=bool(worst < -0.5), ok=bool(-worst <= 5e-3)))
save('q05_hfield', rows, criteria='drift<=1e-5, wobble<=1mm; supplementary: 10 m/s 2 cm sphere pen<=5mm')
