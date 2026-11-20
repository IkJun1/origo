"""질문 11: 스크립트 제어기(L1 손 목표 자세 + L2 휘두르기)로 몸돌을 쥐고 망치돌을 휘둘러 치기, 쥔 도구로 받침돌 내리치기.
손 = 손가락 없는 몸체, 몸 기준 6자유도(미끄럼 3 + 회전 3) 위치 서보(힘·토크 상한). 쥐기 = weld(eq_active 켬/끔).
쥐기 힘 상한은 스크립트: 매 스텝 weld 구속력(efc_force)을 읽어 상한을 넘으면 끈다.
인자: dt. 결과: q11_strike_<dt>.json"""
from common import *
from scenes import *
import manifold3d as m3

DT = float(sys.argv[1]) if len(sys.argv) > 1 else 0.001
G_ = mujoco.mjtGeom
KP, FMAX, KR, TMAX = 3000.0, 300.0, 60.0, 30.0
KV = 2 * np.sqrt(KP * 1.0)     # 손 서보: N/m, N, N*m/rad, N*m (B 설계 전 임시값)


def hull(seed, size):
    return m3.Manifold.hull_points(np.array(stone_points(seed, size, 30))).to_mesh64().vert_properties[:, :3]


CORE, HAMMER, ANVIL = hull(0, 0.1), hull(5, 0.07), hull(9, 0.25)
LH0, RH0 = np.array([0.35, 0.15, 0.8]), np.array([0.35, -0.25, 1.05])


def build(scenario, grip_limit):
    s = mujoco.MjSpec(); s.option.timestep = DT
    s.option.cone = mujoco.mjtCone.mjCONE_ELLIPTIC; s.option.impratio = 100
    s.default.geom.solref = [2 * DT, 1]; s.default.geom.friction = [MU, 0.005, 0.0001]
    s.option.enableflags |= int(mujoco.mjtEnableBit.mjENBL_SPECULATIVE)
    s.worldbody.add_geom(type=G_.mjGEOM_PLANE, size=[0, 0, 1])
    s.add_mesh(name='core', uservert=CORE.flatten()); s.add_mesh(name='ham', uservert=HAMMER.flatten()); s.add_mesh(name='anv', uservert=ANVIL.flatten())
    hands = {}
    for nm, p0 in (('L', LH0), ('R', RH0)):
        b = s.worldbody.add_body(name=nm, pos=p0)
        for ax, typ in [((1, 0, 0), 'slide'), ((0, 1, 0), 'slide'), ((0, 0, 1), 'slide'), ((1, 0, 0), 'hinge'), ((0, 1, 0), 'hinge'), ((0, 0, 1), 'hinge')]:
            jn = f'{nm}{typ[0]}{ax.index(1)}'
            b.add_joint(name=jn, type=mujoco.mjtJoint.mjJNT_SLIDE if typ == 'slide' else mujoco.mjtJoint.mjJNT_HINGE, axis=ax,
                        armature=0.0 if typ == 'slide' else 0.01)
            kp, fl = (KP, FMAX) if typ == 'slide' else (KR, TMAX)
            kv = KV if typ == 'slide' else 2 * np.sqrt(KR * 0.05)
            # 힘 = kp (ctrl - q) - kv qdot. ctrl = q_목표 + (kv/kp) v_목표로 주면 감쇠가 속도 오차에만 걸린다(첫 판은 관절 감쇠라 휘두르기를 막았다)
            s.add_actuator(name=jn, target=jn, trntype=mujoco.mjtTrn.mjTRN_JOINT, gaintype=mujoco.mjtGain.mjGAIN_FIXED, gainprm=[kp] + [0] * 9,
                           biastype=mujoco.mjtBias.mjBIAS_AFFINE, biasprm=[0, -kp, -kv] + [0] * 7, forcerange=[-fl, fl], forcelimited=True)
        b.add_geom(type=G_.mjGEOM_BOX, size=ARM['hand'], mass=0.5, contype=2, conaffinity=2)   # 손끼리만 부딪친다
        hands[nm] = b
    held = {}
    if scenario == 'knap':      # 왼손 = 몸돌, 오른손 = 망치돌
        held['L'] = ('core', LH0 + [0, -0.12, -0.03])   # 손 옆에 쥔다: 위가 비어 있어야 친다(첫 판은 손이 위를 막아 두 손이 부딪쳤다)
        held['R'] = ('ham', RH0 + [0, 0, -0.08 - 0.05])
    else:                       # 오른손 = 망치돌, 땅의 받침돌을 친다
        held['R'] = ('ham', RH0 + [0, 0, -0.08 - 0.05])
        a = s.worldbody.add_body(name='anvil', pos=[0.35, -0.25, 0.12]); a.add_geom(type=G_.mjGEOM_MESH, meshname='anv', density=RHO)   # 고정
    for hn, (mesh, p) in held.items():
        b = s.worldbody.add_body(name=mesh + '_b', pos=p); b.add_freejoint()
        b.add_geom(name=mesh, type=G_.mjGEOM_MESH, meshname=mesh, density=RHO)
        s.add_exclude(bodyname1=hn, bodyname2=mesh + '_b')
        s.add_equality(type=mujoco.mjtEq.mjEQ_WELD, name='grip' + hn, name1=hn, name2=mesh + '_b', objtype=mujoco.mjtObj.mjOBJ_BODY, active=True, solref=[2 * DT, 1],
                       data=[0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1])   # MjSpec 기본 data는 고정점이 (0, 1, 0)이다(MJCF 기본은 0). 상대 자세는 qpos0에서 계산
    m = s.compile(); d = mujoco.MjData(m)
    return m, d


def run(scenario, grip_limit, speed=3.0, angle=0.0):
    m, d = build(scenario, grip_limit)
    act = {m.actuator(i).name: i for i in range(m.nu)}
    eqs = {m.eq(i).name: i for i in range(m.neq)}
    tgt = {'L': LH0.copy(), 'R': RH0.copy()}
    held_mass = {h: m.body_subtreemass[m.body(nm + '_b').id] for h, nm in (('L', 'core'), ('R', 'ham')) if mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_BODY, nm + '_b') >= 0}
    # 타격 목표점: knap = 몸돌의 가장 높은 점, anvil = 받침돌의 가장 높은 점
    mujoco.mj_forward(m, d)
    tgeom = m.geom('core').id if scenario == 'knap' else m.geom(m.body('anvil').geomadr[0]).id if False else [g for g in range(m.ngeom) if m.geom_bodyid[g] == m.body('anvil').id][0]

    def geom_world_verts(g):
        mid = m.geom_dataid[g]; V = m.mesh_vert[m.mesh_vertadr[mid]:m.mesh_vertadr[mid] + m.mesh_vertnum[mid]]
        return V @ d.geom_xmat[g].reshape(3, 3).T + d.geom_xpos[g]
    hg = m.geom('ham').id
    for _ in range(int(0.5 / DT)):            # 안정
        for h in 'LR':
            for i, a in enumerate('xyz'):
                d.ctrl[act[f'{h}s{i}']] = tgt[h][i] - [LH0, RH0]['LR'.index(h)][i] + (held_mass.get(h, 0) + 0.5) * 9.81 / KP * (i == 2)
        mujoco.mj_step(m, d)
    target_pt = geom_world_verts(tgeom)[np.argmax(geom_world_verts(tgeom)[:, 2])]
    ham_low = geom_world_verts(hg)[np.argmin(geom_world_verts(hg)[:, 2])]
    off = ham_low - d.xpos[m.body('R').id]                    # 손 -> 망치 가장 낮은 점
    dirv = np.array([np.sin(angle), 0, -np.cos(angle)])
    RUN, ACC = 0.35, 0.15                                     # 목표점 0.35 m 앞에서 출발, 처음 0.15 m 등가속(첫 판은 속도를 계단으로 줘서 쥐기에 130~180 N이 걸렸다)
    start = target_pt - off - dirv * RUN
    # 들어 올리기: 0.6초 동안 출발점으로
    p_from = d.xpos[m.body('R').id].copy()
    log = dict(torque_peak={'L': 0.0, 'R': 0.0}, hit_t=None, hit_pt=None, v_rel_n=None, impulse=0.0, grip_peak={'L': 0.0, 'R': 0.0}, released={}, max_pen=0.0, pen_time=0.0, drift_before_hit={})
    rel0 = {}
    T_UP = 0.6
    t_acc = 2 * ACC / speed; T_SW = t_acc + (RUN - ACC) / speed
    t = 0.0
    while t < T_UP + T_SW + 0.5:
        vt = np.zeros(3)
        if t < T_UP: tgt['R'] = p_from + (start - p_from) * min(1, t / (T_UP * 0.8))
        elif t < T_UP + T_SW + 0.05 / speed:          # 등가속 -> 등속 휘두르기, 5 cm 지나쳐 멈춤
            tau = t - T_UP
            if tau < t_acc: sdist, sv = 0.5 * (speed / t_acc) * tau ** 2, speed / t_acc * tau
            else: sdist, sv = ACC + speed * (tau - t_acc), speed
            tgt['R'] = start + dirv * sdist; vt = dirv * sv
        for h in 'LR':
            base = [LH0, RH0]['LR'.index(h)]
            for i in range(3):
                d.ctrl[act[f'{h}s{i}']] = tgt[h][i] - base[i] + (held_mass.get(h, 0) + 0.5) * 9.81 / KP * (i == 2 and h not in log['released']) + (KV / KP * vt[i] if h == 'R' else 0)
        mujoco.mj_step(m, d); t += DT
        if abs(t - T_UP) < DT / 2:
            for h in held_mass: rel0[h] = d.xpos[m.body(['core', 'ham']['LR'.index(h)] + '_b').id] - d.xpos[m.body(h).id]
        if T_UP < t and log['hit_t'] is None:
            for h in held_mass:
                if h in rel0: log['drift_before_hit'][h] = max(log['drift_before_hit'].get(h, 0), float(np.linalg.norm(d.xpos[m.body(['core', 'ham']['LR'.index(h)] + '_b').id] - d.xpos[m.body(h).id] - rel0[h])))
        # 접촉: 망치 vs 목표
        for c in range(d.ncon):
            g1, g2 = d.contact.geom[c]
            if {g1, g2} == {hg, tgeom}:
                f6 = np.zeros(6); mujoco.mj_contactForce(m, d, c, f6)
                log['impulse'] += f6[0] * DT
                log['max_pen'] = max(log['max_pen'], -d.contact.dist[c])
                if -d.contact.dist[c] > 1e-3: log['pen_time'] += DT / max(1, d.ncon)
                if log['hit_t'] is None:
                    v6 = np.zeros(6); mujoco.mj_objectVelocity(m, d, mujoco.mjtObj.mjOBJ_GEOM, hg, v6, 0)
                    log['hit_t'], log['hit_pt'] = t, d.contact.pos[c].copy()
                    log['v_rel_n'] = float(-v6[3:] @ d.contact.frame[c][:3] * np.sign(d.contact.frame[c][:3] @ dirv)) if False else float(np.linalg.norm(v6[3:]))
        # 쥐기 구속력 -> 상한 판정
        for h in list(held_mass):
            e = eqs['grip' + h]
            if not d.eq_active[e]: continue
            rows_ = np.nonzero((d.efc_type == mujoco.mjtConstraint.mjCNSTR_EQUALITY) & (d.efc_id == e))[0]
            F = np.linalg.norm(d.efc_force[rows_[:3]]); Tq = np.linalg.norm(d.efc_force[rows_[3:6]])
            log['grip_peak'][h] = max(log['grip_peak'][h], F); log['torque_peak'][h] = max(log['torque_peak'][h], Tq)
            if F > grip_limit or Tq > TMAX:
                d.eq_active[e] = 0; log['released'][h] = round(t, 4)
    err = float(np.linalg.norm(log['hit_pt'] - target_pt)) if log['hit_pt'] is not None else None
    return dict(scenario=scenario, dt=DT, speed=speed, angle=angle, grip_limit=grip_limit, hit=log['hit_t'] is not None, hit_err_mm=None if err is None else err * 1e3,
                v_hit=log['v_rel_n'], v_err=None if log['v_rel_n'] is None else log['v_rel_n'] / speed - 1, impulse_Ns=log['impulse'],
                grip_peak_N={k: round(v, 1) for k, v in log['grip_peak'].items()}, torque_peak_Nm={k: round(v, 2) for k, v in log['torque_peak'].items()}, released=log['released'], max_pen_mm=log['max_pen'] * 1e3,
                drift_before_hit_mm={k: v * 1e3 for k, v in log['drift_before_hit'].items()}, nan=bool(np.isnan(d.qpos).any()))


rows = []
for scen in ['knap', 'anvil']:
    for lim in [2000.0, 100.0]:
        for sp, ang in [(3.0, 0.0), (5.0, 0.4)]:
            r = run(scen, lim, sp, ang)
            r['ok'] = bool(r['hit'] and r['hit_err_mm'] <= 10 and abs(r['v_err']) <= 0.10 and r['max_pen_mm'] <= 0.25 * 50 and not r['nan']
                           and all(v <= 1.0 for v in r['drift_before_hit_mm'].values())
                           and all((h in r['released']) == (r['grip_peak_N'][h] > lim or r['torque_peak_Nm'][h] > TMAX) for h in r['grip_peak_N'] if r['grip_peak_N'][h] > 0))
            rows.append(r)
save(f'q11_strike_{DT}', rows, criteria='hit within 10 mm of target, hit speed within 10%, grip drift before hit <=1mm, release iff force > limit, pen<=25% min dim')
