"""질문 13: MuJoCo 쪽 q13_rope.py와 같은 장면. SAPIEN 관절체에 구 관절이 없어 마디마다 회전 관절 2개(유니버설), 링크 61개(PhysX 상한 64).
결합: 실행 중 create_drive(세계 -> 칼날)로 만들고, 힘은 구동 용수철 늘어남 x 강성으로 추정, 강도를 넘으면 disable."""
from common import *
from scenes import *

KB = 1e6
QX, QZ = [1, 0, 0, 0], [0.7071068, 0, -0.7071068, 0]   # 관절 x축을 세계 x, z로
rows = []
for dt in [0.01, 0.005, 0.002, 0.001]:
    scene, px = make(dt)
    M = mat(MU)
    hb = scene.create_actor_builder(); hb.add_capsule_collision(sapien.Pose([0, 0, HANDLE_Z]), HANDLE_R, 0.1, M); hb.build_static()
    seg_m = np.pi * ROPE_R ** 2 * ROPE_SEG * ROPE_RHO
    ab = scene.create_articulation_builder()
    root = ab.create_link_builder(); root.add_sphere_collision(sapien.Pose([0, -0.02, 0]), 0.02, M)
    root.set_mass_and_inertia(TIP_M / 2, sapien.Pose([0, -0.02, 0]), [1.6e-5] * 3)
    cur = root
    for i in range(ROPE_N):
        la = ab.create_link_builder(cur)
        la.set_joint_properties('revolute', [[-np.inf, np.inf]], sapien.Pose([0, ROPE_SEG if i else 0.0, 0], QX), sapien.Pose([0, 0, 0], QX), damping=1e-4)
        la.set_mass_and_inertia(seg_m / 2, sapien.Pose(), [seg_m * ROPE_SEG ** 2 / 12] * 3)
        lb = ab.create_link_builder(la)
        lb.set_joint_properties('revolute', [[-np.inf, np.inf]], sapien.Pose([0, 0, 0], QZ), sapien.Pose([0, 0, 0], QZ), damping=1e-4)
        lb.add_capsule_collision(sapien.Pose([0, ROPE_SEG / 2, 0], [0.7071068, 0, 0, 0.7071068]), ROPE_R, ROPE_SEG / 2, M)
        lb.set_mass_and_inertia(seg_m / 2, sapien.Pose([0, ROPE_SEG / 2, 0]), [seg_m * ROPE_SEG ** 2 / 12] * 3)
        cur = lb
    tip = ab.create_link_builder(cur)
    tip.set_joint_properties('fixed', [], sapien.Pose([0, ROPE_SEG, 0]), sapien.Pose())
    tip.add_sphere_collision(sapien.Pose([0, 0.02, 0]), 0.02, M); tip.set_mass_and_inertia(TIP_M / 2, sapien.Pose([0, 0.02, 0]), [1.6e-5] * 3)
    ab.set_initial_pose(sapien.Pose(rope_start()))   # LinkBuilder.set_initial_pose는 조용히 무시된다(첫 판에서 끈이 원점에 놓였다)
    try:
        art = ab.build(fix_root_link=False)
    except Exception as ex:
        rows.append(dict(part='rope', dt=dt, error=str(ex)[:200], ok=False)); continue
    links = art.links
    for l in links:
        for sh in l.collision_shapes: sh.set_collision_groups([1, 1, 1, 7])   # 끈 마디끼리는 부딪치지 않는다(마디당 링크 2개라 이웃 마디가 부모-자식이 아니다)
    for j in art.joints:
        if j.dof: j.set_armature(np.full(j.dof, 1e-6, np.float32))       # MuJoCo 쪽과 같은 관절 armature
    blade_e, blade_c = box(scene, [0.06, 0.02, 0.03], [0, 0.3, HANDLE_Z], M, RHO)
    blade_c.set_disable_gravity(True)
    E, nan = [], False
    t0 = time.perf_counter()
    t_phys = 0.0
    for i in range(int(3.0 / dt)):
        ta = time.perf_counter(); px.step(); t_phys += time.perf_counter() - ta
        if i % 5: continue          # 에너지는 5스텝마다(계산 시간에서 뺀다)
        ke = pe = 0.0
        for l in links:
            v = np.array(l.linear_velocity, float); w = np.array(l.angular_velocity, float)
            cm = l.entity_pose * l.cmass_local_pose
            qw, qx, qy, qz = np.array(cm.q, float) / np.linalg.norm(cm.q)
            R = np.array([[1 - 2 * (qy * qy + qz * qz), 2 * (qx * qy - qz * qw), 2 * (qx * qz + qy * qw)], [2 * (qx * qy + qz * qw), 1 - 2 * (qx * qx + qz * qz), 2 * (qy * qz - qx * qw)], [2 * (qx * qz - qy * qw), 2 * (qy * qz + qx * qw), 1 - 2 * (qx * qx + qy * qy)]])
            wl = R.T @ w                                                        # 주축 좌표의 각속도
            ke += 0.5 * l.mass * v @ v + 0.5 * float(np.dot(np.array(l.inertia, float), wl * wl))   # 첫 판은 주관성 최댓값으로 어림했다
            pe += l.mass * 9.81 * float(cm.p[2])
        E.append(ke + pe)
        if np.isnan(E[-1]): nan = True; break
    wall = time.perf_counter() - t0
    E = np.array(E); w = max(1, int(0.1 / dt / 5))
    Eref = (TIP_M + ROPE_N * seg_m) * 9.81 * ROPE_N * ROPE_SEG
    rate = float(max(0.0, (E[w:] - E[:-w]).max()) / Eref / 0.1) if len(E) > w and not nan else float('nan')
    pts = [np.array(l.entity_pose.p, float) for l in links[::2]]
    theta = wrap_angle(pts)
    row = dict(part='rope', dt=dt, nan=nan, energy_increase_rate_per_s=rate, rtf=3.0 / t_phys, tip_z=float(links[-1].entity_pose.p[2]), wrap_angle=theta, links=len(links),
               ok=bool(not nan and rate <= 0.001))
    if not nan:
        Fb = capstan_strength(theta)
        blade_c.set_disable_gravity(False)
        bond = scene.create_drive(None, blade_e.pose, blade_c, sapien.Pose())        # 실행 중에 결합을 만든다
        for f in (bond.set_drive_property_x, bond.set_drive_property_y, bond.set_drive_property_z): f(KB, 2 * np.sqrt(KB * blade_c.mass), 3.4e38)
        bond.set_drive_property_slerp(1e4, 2 * np.sqrt(1e4 * 1e-4), 3.4e38); bond.set_drive_target(sapien.Pose())
        anchor = blade_e.pose
        released, peak = None, 0.0
        for i in range(int(1.2 / dt)):
            load = min(2.5 * Fb, 2.5 * Fb * i * dt)
            blade_c.add_force_at_point([0, 0, -load], blade_e.pose.p)
            px.step()
            if released is None:
                F = KB * float(np.linalg.norm(np.array(blade_e.pose.p) - np.array(anchor.p))); peak = max(peak, F)
                if F > Fb: bond.disable(); released = load
        row.update(bond_strength_N=Fb, released_at_load_N=released, bond_peak_N=peak,
                   bond_ok=bool(released is not None and abs(released - Fb) <= max(0.15 * Fb, 2.5 * Fb * dt * 2)))
    rows.append(row)
save('q13_rope', rows, criteria='rope: no NaN, energy increase <=0.1%/s; bond: releases when load reaches capstan strength (+-15%)')
