"""질문 13: 끈 = 30마디 사슬(볼 관절). 자루(고정 원기둥)에 걸쳐 늘어뜨리고 끝에 0.2 kg.
(가) 안정한 가장 큰 dt: NaN 0, 근거 없는 에너지 증가 <= 0.1%/s(0.1초 창의 최대 증가율, 기준 에너지 = 전체 무게 x 끈 길이). 마디 사이 벌어짐은 축소 좌표라 0.
(나) 감긴 각 -> 캡스턴 강도 -> 칼날과 자루를 잇는 weld(미리 선언, 꺼 둠)를 켬 -> 칼날에 하중을 올려 강도를 넘으면 끈다."""
from common import *
from scenes import *

G_ = mujoco.mjtGeom


def build(dt):
    s = mujoco.MjSpec(); s.option.timestep = dt
    s.option.cone = mujoco.mjtCone.mjCONE_ELLIPTIC; s.option.impratio = 100
    s.default.geom.solref = [2 * dt, 1]; s.default.geom.friction = [MU, 0.005, 0.0001]
    s.worldbody.add_geom(name='handle', type=G_.mjGEOM_CAPSULE, size=[HANDLE_R, 0.1, 0], pos=[0, 0, HANDLE_Z], quat=[0.7071068, 0, 0.7071068, 0])
    p0 = rope_start()
    parent = s.worldbody.add_body(name='r0', pos=p0); parent.add_freejoint()
    parent.add_geom(type=G_.mjGEOM_SPHERE, size=[0.02, 0, 0], mass=TIP_M / 2, pos=[0, -0.02, 0])   # 양 끝에 0.1 kg씩(첫 판은 한쪽만 달아 끈이 미끄러져 떨어졌다)
    for i in range(ROPE_N):
        if i > 0:
            parent = parent.add_body(name=f'r{i}', pos=[0, ROPE_SEG, 0]); parent.add_joint(type=mujoco.mjtJoint.mjJNT_BALL, damping=1e-4, armature=1e-6)
        parent.add_geom(type=G_.mjGEOM_CAPSULE, fromto=[0, 0, 0, 0, ROPE_SEG, 0], size=[ROPE_R, 0, 0], density=ROPE_RHO)
    tip = parent.add_body(name='tip', pos=[0, ROPE_SEG, 0]); tip.add_geom(type=G_.mjGEOM_SPHERE, size=[0.02, 0, 0], mass=TIP_M / 2, pos=[0, 0.02, 0])
    blade = s.worldbody.add_body(name='blade', pos=[0, 0.3, HANDLE_Z]); blade.add_freejoint()
    blade.add_geom(type=G_.mjGEOM_BOX, size=[0.06, 0.02, 0.03], density=RHO)   # 약 0.25 kg(첫 판 9.5 g은 weld 힘이 하중의 3~4배로 튀었다)
    s.add_equality(type=mujoco.mjtEq.mjEQ_WELD, name='bond', name1='blade', name2='world', objtype=mujoco.mjtObj.mjOBJ_BODY, active=False, solref=[2 * dt, 1],
                   data=[0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1])
    m = s.compile(); d = mujoco.MjData(m)
    m.opt.enableflags |= int(mujoco.mjtEnableBit.mjENBL_ENERGY)
    return m, d


rows = []
for dt in [0.01, 0.005, 0.002, 0.001]:
    m, d = build(dt)
    s_floor = None
    bl = m.body('blade').id; jb = m.jnt_dofadr[m.body_jntadr[bl]]
    d.eq_active[0] = 0
    E, worst_rate, nan = [], 0.0, False
    blade_hold = True
    t0 = time.perf_counter()
    for i in range(int(3.0 / dt)):
        d.qfrc_applied[jb:jb + 6] = 0
        d.qfrc_applied[jb + 2] = m.body_mass[bl] * 9.81      # 시험 (가) 동안 칼날은 중력을 지워 공중에 둔다
        d.qvel[jb:jb + 6] = 0
        mujoco.mj_step(m, d)
        if np.isnan(d.qpos).any(): nan = True; break
        E.append(d.energy.sum())
    wall = time.perf_counter() - t0
    E = np.array(E); w = max(1, int(0.1 / dt))
    Eref = (TIP_M + ROPE_N * np.pi * ROPE_R ** 2 * ROPE_SEG * ROPE_RHO) * 9.81 * ROPE_N * ROPE_SEG
    if len(E) > w:
        inc = E[w:] - np.minimum.accumulate(E)[:-w]
        worst_rate = float(max(0.0, (E[w:] - E[:-w]).max()) / Eref / 0.1)
    pts = [d.xpos[m.body(f'r{i}').id] for i in range(ROPE_N)] + [d.xpos[m.body('tip').id]]
    theta = wrap_angle(pts)
    row = dict(part='rope', dt=dt, nan=nan, energy_increase_rate_per_s=worst_rate, rtf=3.0 / wall, tip_z=float(d.xpos[m.body('tip').id][2]), wrap_angle=theta,
               ok=bool(not nan and worst_rate <= 0.001))
    # (나) 결합: 감긴 각에서 강도를 구해 weld를 켜고 칼날을 아래로 당긴다(0 -> 200 N, 1초)
    if not nan:
        Fb = capstan_strength(theta)
        d.eq_active[0] = 1
        rel_set = False
        released_at, peak = None, 0.0
        for i in range(int(1.2 / dt)):
            load = min(2.5 * Fb, 2.5 * Fb * i * dt)
            d.xfrc_applied[bl, 2] = -load
            mujoco.mj_step(m, d)
            if d.eq_active[0]:
                r_ = np.nonzero((d.efc_type == mujoco.mjtConstraint.mjCNSTR_EQUALITY) & (d.efc_id == 0))[0]
                F = float(np.linalg.norm(d.efc_force[r_[:3]])); peak = max(peak, F)
                if F > Fb: d.eq_active[0] = 0; released_at = load
        row.update(bond_strength_N=Fb, released_at_load_N=released_at, bond_peak_N=peak,
                   bond_ok=bool(released_at is not None and abs(released_at - Fb) <= max(0.15 * Fb, 2.5 * Fb * dt * 2)))
    rows.append(row)
save('q13_rope', rows, criteria='rope: no NaN, energy increase <=0.1%/s; bond: releases when load reaches capstan strength (+-15%)')
