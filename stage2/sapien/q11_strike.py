"""질문 11: MuJoCo 쪽 q11_strike.py와 같은 장면. 손 = 동적 몸체를 세계 기준 D6 구동(축별 힘 상한)으로 목표 자세에 묶는다(L1).
쥐기 = 손과 물체 사이 D6 구동(SAPIEN에 고정 관절이 없다). 쥐기 힘은 구동 용수철의 늘어남 x 강성으로 추정한다(구속력을 읽는 API가 없다).
상한을 넘으면 구동을 끈다(disable). 인자: dt."""
from common import *
from scenes import *
import manifold3d as m3

DT = float(sys.argv[1]) if len(sys.argv) > 1 else 0.002
KP, FMAX, KR, TMAX = 3000.0, 300.0, 60.0, 30.0
KV = 2 * np.sqrt(KP * 1.0)
KG, KGR = 1e6, 1e4           # 쥐기 구동 강성(N/m, N*m/rad)


def hull(seed, size):
    return m3.Manifold.hull_points(np.array(stone_points(seed, size, 30))).to_mesh64().vert_properties[:, :3]


CORE, HAMMER, ANVIL = hull(0, 0.1), hull(5, 0.07), hull(9, 0.25)
LH0, RH0 = np.array([0.35, 0.15, 0.8]), np.array([0.35, -0.25, 1.05])


def convex(scene, V, pos, static=False):
    c = physx.PhysxRigidStaticComponent() if static else physx.PhysxRigidDynamicComponent()
    sh = physx.PhysxCollisionShapeConvexMesh(V.astype(np.float32), np.ones(3, np.float32), mat(MU)); sh.set_density(RHO)
    c.attach(sh); e = sapien.Entity(); e.add_component(c); e.set_pose(sapien.Pose(pos)); scene.add_entity(e)
    return e, c, sh


def build(scenario):
    scene, px = make(DT)
    scene.add_ground(0, render=False, material=mat(MU))
    hands, held, drives = {}, {}, {}
    for nm, p0 in (('L', LH0), ('R', RH0)):
        e, c = box(scene, ARM['hand'], p0, mat(MU), 0.5 / (8 * np.prod(ARM['hand'])))   # 0.5 kg. 첫 판은 밀도 1에 set_mass만 해 관성이 1e-7로 남아 쥐기가 풀렸다
        for sh in c.collision_shapes: sh.set_collision_groups([2, 2, 0, 0])      # 손끼리만 부딪친다
        dv = scene.create_drive(None, sapien.Pose(p0), c, sapien.Pose())
        for f in (dv.set_drive_property_x, dv.set_drive_property_y, dv.set_drive_property_z): f(KP, KV, FMAX)
        dv.set_drive_property_slerp(KR, 2 * np.sqrt(KR * 0.05), TMAX)
        dv.set_drive_target(sapien.Pose()); hands[nm] = (e, c, dv)
    items = {'L': ('core', CORE, LH0 + [0, -0.12, -0.03]), 'R': ('ham', HAMMER, RH0 + [0, 0, -0.08 - 0.05])} if scenario == 'knap' else {'R': ('ham', HAMMER, RH0 + [0, 0, -0.08 - 0.05])}
    anvil = convex(scene, ANVIL, [0.35, -0.25, 0.12], static=True) if scenario == 'anvil' else None
    for h, (nm, V, p) in items.items():
        e, c, sh = convex(scene, V, p)
        sh.set_collision_groups([1, 1, 0, 0])
        he, hc, _ = hands[h]
        rel = he.pose.inv() * e.pose
        g = scene.create_drive(hc, rel, c, sapien.Pose())
        for f in (g.set_drive_property_x, g.set_drive_property_y, g.set_drive_property_z): f(KG, 2 * np.sqrt(KG * 1.0), 3.4e38)
        g.set_drive_property_slerp(KGR, 2 * np.sqrt(KGR * 0.01), 3.4e38)
        g.set_drive_target(sapien.Pose()); held[h] = (e, c, g, rel)
    return scene, px, hands, held, anvil


def run(scenario, grip_limit, speed=3.0, angle=0.0):
    scene, px, hands, held, anvil = build(scenario)
    masses = {h: held[h][1].mass for h in held}
    tgt = {'L': LH0.copy(), 'R': RH0.copy()}
    ham_e, ham_c = held['R'][0], held['R'][1]
    tgt_e = held['L'][0] if scenario == 'knap' else anvil[0]
    tgt_V = CORE if scenario == 'knap' else ANVIL

    def world(e, V):
        P = e.pose; q = np.array(P.q, float); q /= np.linalg.norm(q); w, x, y, z = q
        R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
        return V @ R.T + np.array(P.p, float)

    def apply(vt):
        for h in 'LR':
            base = [LH0, RH0]['LR'.index(h)]
            g = (masses.get(h, 0) + 0.5) * 9.81 / KP if h not in log['released'] and h in held else 0.5 * 9.81 / KP
            hands[h][2].set_drive_target(sapien.Pose(tgt[h] - base + [0, 0, g]))
            hands[h][2].set_drive_velocity_target(vt if h == 'R' else np.zeros(3), np.zeros(3))
    log = dict(torque_peak={h: 0.0 for h in held}, hit_t=None, hit_pt=None, v=None, grip_peak={h: 0.0 for h in held}, released={}, max_pen=0.0, drift={})
    for _ in range(int(0.5 / DT)):
        apply(np.zeros(3)); px.step()
    target_pt = world(tgt_e, tgt_V)[np.argmax(world(tgt_e, tgt_V)[:, 2])]
    Wh = world(ham_e, HAMMER); off = Wh[np.argmin(Wh[:, 2])] - np.array(hands['R'][0].pose.p, float)
    dirv = np.array([np.sin(angle), 0, -np.cos(angle)])
    RUN, ACC = 0.35, 0.15
    start = target_pt - off - dirv * RUN
    p_from = np.array(hands['R'][0].pose.p, float)
    T_UP = 0.6; t_acc = 2 * ACC / speed; T_SW = t_acc + (RUN - ACC) / speed
    rel0 = {}; t = 0.0; v_prev = np.zeros(3)
    while t < T_UP + T_SW + 0.5:
        vt = np.zeros(3)
        if t < T_UP: tgt['R'] = p_from + (start - p_from) * min(1, t / (T_UP * 0.8))
        elif t < T_UP + T_SW + 0.05 / speed:
            tau = t - T_UP
            if tau < t_acc: sd, sv = 0.5 * (speed / t_acc) * tau ** 2, speed / t_acc * tau
            else: sd, sv = ACC + speed * (tau - t_acc), speed
            tgt['R'] = start + dirv * sd; vt = dirv * sv
        apply(vt)
        v_prev = np.array(ham_c.linear_velocity, float)
        px.step(); t += DT
        if abs(t - T_UP) < DT / 2:
            for h in held: rel0[h] = np.array(held[h][0].pose.p, float) - np.array(hands[h][0].pose.p, float)
        if T_UP < t and log['hit_t'] is None:
            for h in held:
                if h in rel0 and h not in log['released']:
                    log['drift'][h] = max(log['drift'].get(h, 0), float(np.linalg.norm(np.array(held[h][0].pose.p, float) - np.array(hands[h][0].pose.p, float) - rel0[h])))
        for cc in px.get_contacts():
            ents = {b.entity for b in cc.bodies}
            if ents == {ham_e, tgt_e}:
                for pt in cc.points:
                    log['max_pen'] = max(log['max_pen'], -pt.separation)
                if log['hit_t'] is None and len(cc.points):
                    log['hit_t'], log['hit_pt'], log['v'] = t, np.array(cc.points[0].position, float), float(np.linalg.norm(v_prev))
        for h, (e, c, g, rel) in held.items():
            if h in log['released']: continue
            r = (hands[h][0].pose * rel).inv() * e.pose        # 구동 목표(항등)에 대한 어긋남
            F = KG * np.linalg.norm(r.p); ang = 2 * np.arccos(min(1.0, abs(float(r.q[0])))); Tq = KGR * ang
            log['grip_peak'][h] = max(log['grip_peak'][h], F); log['torque_peak'][h] = max(log['torque_peak'][h], Tq)
            if F > grip_limit or Tq > TMAX:
                g.disable(); log['released'][h] = round(t, 4)
    err = None if log['hit_pt'] is None else float(np.linalg.norm(log['hit_pt'] - target_pt))
    pos = np.array([held[h][0].pose.p for h in held])
    return dict(scenario=scenario, dt=DT, speed=speed, angle=angle, grip_limit=grip_limit, hit=log['hit_t'] is not None, hit_err_mm=None if err is None else err * 1e3,
                v_hit=log['v'], v_err=None if log['v'] is None else log['v'] / speed - 1, grip_peak_N={k: round(v, 1) for k, v in log['grip_peak'].items()},
                torque_peak_Nm={k: round(v, 2) for k, v in log['torque_peak'].items()}, released=log['released'], max_pen_mm=log['max_pen'] * 1e3,
                drift_before_hit_mm={k: v * 1e3 for k, v in log['drift'].items()}, nan=bool(np.isnan(pos).any()))


rows = []
for scen in ['knap', 'anvil']:
    for lim in [2000.0, 100.0]:
        for sp, ang in [(3.0, 0.0), (5.0, 0.4)]:
            r = run(scen, lim, sp, ang)
            r['ok'] = bool(r['hit'] and r['hit_err_mm'] <= 10 and abs(r['v_err']) <= 0.10 and r['max_pen_mm'] <= 0.25 * 50 and not r['nan']
                           and all(v <= 1.0 for v in r['drift_before_hit_mm'].values())
                           and all((h in r['released']) == (r['grip_peak_N'][h] > lim or r['torque_peak_Nm'][h] > TMAX) for h in r['grip_peak_N']))
            rows.append(r)
save(f'q11_strike_{DT}', rows, criteria='same as mujoco/q11_strike.py; grip force estimated from drive spring stretch')
