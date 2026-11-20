"""질문 5: 평평한 지형 위의 반지름 0.5 m 철구. SAPIEN은 높이장 형상을 노출하지 않아 같은 격자(0.15 m)의 삼각형 메시를 쓴다.
기준: 정지 구의 10초 평균 이동 <= 1e-5 m/s, 1 m/s로 구르는 구의 높이 흔들림 <= 1 mm. 보충: 10 m/s 지름 2 cm 구 낙하."""
from common import *
from scenes import *

N, CELL, R = 65, 0.15, 0.5
half = (N - 1) * CELL / 2
xs = np.arange(N) * CELL - half
V = np.array([[x, y, 0.0] for y in xs for x in xs], np.float32)
T = np.array([t for j in range(N - 1) for i in range(N - 1) for t in ([j * N + i, j * N + i + 1, (j + 1) * N + i + 1], [j * N + i, (j + 1) * N + i + 1, (j + 1) * N + i])], np.uint32)


def scene(dt, **kw):
    sc, px = make(dt, **kw)
    ent = sapien.Entity()
    st = physx.PhysxRigidStaticComponent()
    st.attach(physx.PhysxCollisionShapeTriangleMesh(V, T, np.ones(3, np.float32), mat(MU)))
    ent.add_component(st); sc.add_entity(ent)
    return sc, px


rows = []
for dt in DTS:
    sc, px = scene(dt)
    a, c = sphere(sc, R, [0.07, 0.04, R], mat(MU), STEEL)
    for _ in range(int(1.0 / dt)): px.step()
    p0 = a.pose.p.copy()
    for _ in range(int(10.0 / dt)): px.step()
    drift = np.linalg.norm(a.pose.p - p0) / 10
    sc, px = scene(dt)
    a, c = sphere(sc, R, [0.07, 0.04, R], mat(MU), STEEL)
    for _ in range(int(1.0 / dt)): px.step()
    z0 = a.pose.p[2]; c.set_linear_velocity([1, 0, 0]); c.set_angular_velocity([0, 1 / R, 0])
    zs = []
    for _ in range(int(3.0 / dt)):
        px.step(); zs.append(a.pose.p[2] - z0)
    wob = float(np.abs(zs).max())
    rows.append(dict(test='steel_ball', dt=dt, drift_m_s=drift, rest_pen_mm=(R - p0[2]) * 1e3, roll_wobble_mm=wob * 1e3, roll_dist_m=a.pose.p[0] - 0.07,
                     y_dev_mm=(a.pose.p[1] - 0.04) * 1e3, ok=bool(drift <= 1e-5 and wob <= 1e-3)))
    for big in [False, True]:
        worst = 0.0
        for k in range(5):
            sc, px = scene(dt, gravity=(0, 0, 0), contact_offset=(BULLET_V * dt / 2 + 0.005) if big else 0.01)
            a, c = sphere(sc, BULLET_R, [0.07, 0.04, 0.2 + k * BULLET_V * dt / 5], mat(MU), RHO)
            c.set_linear_velocity([0, 0, -BULLET_V])
            zmin = 1.0
            for _ in range(int(0.3 / dt)):
                px.step(); zmin = min(zmin, a.pose.p[2] - BULLET_R)
            worst = min(worst, zmin)
        rows.append(dict(test='small_fast_drop', offset_v_dt=big, dt=dt, max_pen_mm=-worst * 1e3, through=bool(worst < -0.5), ok=bool(-worst <= 5e-3)))
save('q05_hfield', rows, criteria='drift<=1e-5, wobble<=1mm; supplementary: 10 m/s 2 cm sphere pen<=5mm')
