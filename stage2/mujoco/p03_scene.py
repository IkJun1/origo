"""P03 기준 장면의 강체 속도(감각 없음, 접촉 읽기 포함).
개체 8명(지형 구속 몸통: x·y 미끄럼 + z 회전, 팔 6자유도 x2, 손가락 없는 손), 깨어 있는 물체 200개(오른손이 쥔 돌 8개 포함),
잠든 물체 5,000개, 128 m 높이장. 기준: P02 실시간 4배 이상.
인자: dt, 스레드 수. 결과는 p03_<dt>_<threads>.json"""
from common import *
from scenes import *
import manifold3d as m3

DT = float(sys.argv[1]) if len(sys.argv) > 1 else 0.002
NT = int(sys.argv[2]) if len(sys.argv) > 2 else 0
SIM = float(sys.argv[3]) if len(sys.argv) > 3 else 3.0
G_ = mujoco.mjtGeom
FR = [MU, 0.005, 0.0001]
t_build0 = time.perf_counter()
s = mujoco.MjSpec(); s.option.timestep = DT
s.option.cone = mujoco.mjtCone.mjCONE_ELLIPTIC; s.option.impratio = 100
s.option.enableflags |= int(mujoco.mjtEnableBit.mjENBL_SLEEP)
s.memory = 2 ** 31   # 기본 arena(nv^2 비례, 수십 GB)를 쓰지 않는다
s.add_default('d', s.default)  # (기본 클래스 유지)
s.default.geom.solref = [2 * DT, 1]
s.default.geom.friction = FR
xs, H = terrain_grid()
lo, hi = H.min(), H.max()
s.add_hfield(name='ter', nrow=TER_N, ncol=TER_N, size=[TER_HALF, TER_HALF, hi - lo, 0.5], userdata=((H - lo) / (hi - lo)).flatten().tolist())
s.worldbody.add_geom(type=G_.mjGEOM_HFIELD, hfieldname='ter', pos=[0, 0, lo])
# 잠든 물체: 처음부터 잠든 상태로 둔다(body sleep='init')
for i, (h, p) in enumerate(p03_sleeping()):
    b = s.worldbody.add_body(pos=p); b.add_freejoint(); b.sleep = mujoco.mjtSleepPolicy.mjSLEEP_INIT
    b.add_geom(type=G_.mjGEOM_BOX, size=h, density=RHO)
# 깨어 있는 물체
awake_bodies = []
for i, (kind, sz, p) in enumerate(p03_awake()):
    b = s.worldbody.add_body(name=f'w{i}', pos=p); b.add_freejoint(); b.sleep = mujoco.mjtSleepPolicy.mjSLEEP_NEVER
    if kind == 'stone':
        V = m3.Manifold.hull_points(np.array(stone_points(sz[0], sz[1], 24))).to_mesh64().vert_properties[:, :3]
        s.add_mesh(name=f'ms{i}', uservert=V.flatten())
        b.add_geom(type=G_.mjGEOM_MESH, meshname=f'ms{i}', density=RHO)
    elif kind == 'frag':
        b.add_geom(type=G_.mjGEOM_BOX, size=sz, density=RHO)
    else:
        b.add_geom(type=G_.mjGEOM_CAPSULE, size=[sz[0], sz[1]], quat=[0.7071068, 0, 0.7071068, 0], density=600)
    awake_bodies.append(f'w{i}')
# 개체
acts = []
for k, (ax, ay) in enumerate(AGENTS):
    t = s.worldbody.add_body(name=f'a{k}', pos=[ax, ay, 0]); t.sleep = mujoco.mjtSleepPolicy.mjSLEEP_NEVER
    for nm, typ, axis in [('x', mujoco.mjtJoint.mjJNT_SLIDE, [1, 0, 0]), ('y', mujoco.mjtJoint.mjJNT_SLIDE, [0, 1, 0]), ('yaw', mujoco.mjtJoint.mjJNT_HINGE, [0, 0, 1])]:
        t.add_joint(name=f'a{k}{nm}', type=typ, axis=axis, damping=50)
        s.add_actuator(name=f'a{k}{nm}', target=f'a{k}{nm}', trntype=mujoco.mjtTrn.mjTRN_JOINT, gaintype=mujoco.mjtGain.mjGAIN_FIXED, gainprm=[2000] + [0] * 9,
                       biastype=mujoco.mjtBias.mjBIAS_AFFINE, biasprm=[0, 0, -2000] + [0] * 7, forcerange=[-800, 800], forcelimited=True)   # 속도 서보
    t.add_geom(type=G_.mjGEOM_CAPSULE, size=[0.18, 0.5], pos=[0, 0, 0.9], mass=60, contype=2, conaffinity=1)   # 몸통은 지형과 충돌하지 않는다(구속)
    for side in (-1, 1):
        parent = t.add_body(pos=[0, ARM['shoulder_y'] * side, ARM['shoulder_z']])
        chain = [(parent, [0, 0, 0])]
        cur = parent
        for j, axis in enumerate(ARM_AXES):
            if j == 3:
                cur = cur.add_body(pos=[0, 0, -ARM['upper']])
            elif j == 4:
                cur = cur.add_body(pos=[0, 0, -ARM['fore']])
            jn = f'a{k}s{side}j{j}'
            cur.add_joint(name=jn, type=mujoco.mjtJoint.mjJNT_HINGE, axis=axis, damping=2, armature=0.01)
            s.add_actuator(name=jn, target=jn, trntype=mujoco.mjtTrn.mjTRN_JOINT, gaintype=mujoco.mjtGain.mjGAIN_FIXED, gainprm=[150] + [0] * 9,
                           biastype=mujoco.mjtBias.mjBIAS_AFFINE, biasprm=[0, -150, -10] + [0] * 7, forcerange=[-80, 80], forcelimited=True)
            if j == 2: cur.add_geom(type=G_.mjGEOM_CAPSULE, fromto=[0, 0, 0, 0, 0, -ARM['upper']], size=[0.04, 0, 0], mass=2.0)
            if j == 3: cur.add_geom(type=G_.mjGEOM_CAPSULE, fromto=[0, 0, 0, 0, 0, -ARM['fore']], size=[0.035, 0, 0], mass=1.5)
        hand = cur.add_body(name=f'a{k}h{side}', pos=[0, 0, -0.04])
        hand.add_geom(type=G_.mjGEOM_BOX, size=ARM['hand'], mass=0.5)
# 오른손이 돌 하나를 쥔다(weld, 실행 중 켜고 끔)
for k in range(8):
    s.add_exclude(bodyname1=f'a{k}h1', bodyname2=f'w{k}')
    s.add_equality(type=mujoco.mjtEq.mjEQ_WELD, name1=f'a{k}h1', name2=f'w{k}', objtype=mujoco.mjtObj.mjOBJ_BODY, active=True, solref=[2 * DT, 1],
                       data=[0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1])   # MjSpec 기본 data는 고정점이 (0, 1, 0)이다(MJCF 기본은 0). 상대 자세는 qpos0에서 계산
m = s.compile(); d = mujoco.MjData(m)
if NT: mujoco.mju_threadpool(d, NT)
t_build = time.perf_counter() - t_build0
aid = {m.actuator(i).name: i for i in range(m.nu)}
wids = [m.body(n).id for n in awake_bodies]
wdof = [m.jnt_dofadr[m.body_jntadr[b]] for b in wids]
rng = np.random.default_rng(0)


def control(t):
    for k in range(8):
        vx, vy, wz = torso_vel(k, t)
        d.ctrl[aid[f'a{k}x']], d.ctrl[aid[f'a{k}y']], d.ctrl[aid[f'a{k}yaw']] = vx, vy, wz
        for side in (-1, 1):
            for j in range(6):
                d.ctrl[aid[f'a{k}s{side}j{j}']] = arm_target(k, side, j, t)


def kick(step):
    if step % int(0.25 / DT) == 0:   # 0.25초마다 깨어 있는 물체 10개를 친다
        for i in rng.choice(np.arange(8, 200), 10, replace=False):
            d.qvel[wdof[i]:wdof[i] + 3] += [rng.uniform(-1, 1), rng.uniform(-1, 1), 1.0]


def read_contacts():
    n = d.ncon
    c = d.contact
    return np.array(c.geom[:n]), np.array(c.pos[:n]), np.array(c.frame[:n, :3]), d.efc_force[c.efc_address[:n]].copy()


nsettle = int(1.0 / DT)
for i in range(nsettle):
    control(d.time); mujoco.mj_step(m, d)
tstep = tread = 0.0
ncon, awake = [], []
nmeas = int(SIM / DT)
for i in range(nmeas):
    control(d.time); kick(i)
    t0 = time.perf_counter(); mujoco.mj_step(m, d); t1 = time.perf_counter()
    read_contacts(); t2 = time.perf_counter()
    tstep += t1 - t0; tread += t2 - t1
    ncon.append(d.ncon); awake.append(d.nbody_awake)
wall = tstep + tread
row = dict(dt=DT, threads=NT, sim_s=SIM, build_s=t_build, nbody=m.nbody, nv=m.nv, ms_step=tstep / nmeas * 1e3, ms_contact_read=tread / nmeas * 1e3,
           rtf_physics_plus_read=SIM / wall, ncon_mean=float(np.mean(ncon)), awake_bodies_mean=float(np.mean(awake)),
           nan=bool(np.isnan(d.qpos).any()), ok=bool(SIM / wall >= 4.0))
row['warnings'] = int(d.warning[int(mujoco.mjtWarning.mjWARN_BADQACC)].number)
row['ok'] = bool(row['ok'] and row['warnings'] == 0)
save(f'p03_{DT}_{NT}', [row], criteria='RTF>=4 (rigid only + contact read, no sensors, Python control loop included in neither)')
