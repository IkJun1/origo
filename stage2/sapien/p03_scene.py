"""P03 기준 장면의 강체 속도(감각 없음, 접촉 읽기 포함). MuJoCo 쪽(p03_scene.py)과 같은 장면.
개체 = 관절체: 고정 뿌리 -> x 미끄럼 -> y 미끄럼 -> z 회전(몸통) -> 팔 6관절 x2 -> 손. 쥔 돌은 D6 구동(SAPIEN에 고정 관절이 노출되지 않음).
지형은 높이장이 노출되지 않아 삼각형 메시(257x257, 13만 삼각형). 기준: P02 실시간 4배 이상."""
from common import *
from scenes import *
import manifold3d as m3

DT = float(sys.argv[1]) if len(sys.argv) > 1 else 0.002
NW = int(sys.argv[2]) if len(sys.argv) > 2 else 0
SIM = float(sys.argv[3]) if len(sys.argv) > 3 else 3.0
t_build0 = time.perf_counter()
scene, px = make(DT, workers=NW, sleep=0.005)
M = mat(MU)
# 지형
xs, H = terrain_grid()
X, Y = np.meshgrid(xs, xs)
V = np.stack([X.ravel(), Y.ravel(), H.ravel()], 1).astype(np.float32)
N = TER_N
T = np.array([t for j in range(N - 1) for i in range(N - 1) for t in ([j * N + i, j * N + i + 1, (j + 1) * N + i + 1], [j * N + i, (j + 1) * N + i + 1, (j + 1) * N + i])], np.uint32)
ent = sapien.Entity(); st = physx.PhysxRigidStaticComponent()
st.attach(physx.PhysxCollisionShapeTriangleMesh(V, T, np.ones(3, np.float32), M)); ent.add_component(st); scene.add_entity(ent)
# 잠든 물체
sleepers = [box(scene, h, p, M, RHO) for h, p in p03_sleeping()]
# 깨어 있는 물체
awake = []
for i, (kind, sz, p) in enumerate(p03_awake()):
    c = physx.PhysxRigidDynamicComponent()
    if kind == 'stone':
        Vs = m3.Manifold.hull_points(np.array(stone_points(sz[0], sz[1], 24))).to_mesh64().vert_properties[:, :3].astype(np.float32)
        sh = physx.PhysxCollisionShapeConvexMesh(Vs, np.ones(3, np.float32), M)
    elif kind == 'frag':
        sh = physx.PhysxCollisionShapeBox(np.array(sz, np.float32), M)
    else:
        sh = physx.PhysxCollisionShapeCapsule(sz[0], sz[1], M)
    sh.set_density(RHO if kind != 'stick' else 600.0)
    if i < 8: sh.set_collision_groups([4, 1, 0, 0])      # 쥔 돌은 손과 부딪치지 않는다
    c.attach(sh); c.set_sleep_threshold(0.0)
    e = sapien.Entity(); e.add_component(c); e.set_pose(sapien.Pose(p)); scene.add_entity(e)
    awake.append((e, c))
# 개체
Q = {(1, 0, 0): [1, 0, 0, 0], (0, 1, 0): [0.7071068, 0, 0, 0.7071068], (0, 0, 1): [0.7071068, 0, -0.7071068, 0]}   # x축을 관절 축으로 돌리는 자세


def small_link(ab, parent, typ, axis, pos, lim=None):
    lb = ab.create_link_builder(parent)
    lb.set_joint_properties(typ, [lim or [-np.inf, np.inf]], sapien.Pose(pos, Q[axis]), sapien.Pose([0, 0, 0], Q[axis]))
    return lb


agents = []
for k, (ax, ay) in enumerate(AGENTS):
    ab = scene.create_articulation_builder()
    root = ab.create_link_builder(); root.set_mass_and_inertia(1.0, sapien.Pose(), [0.01] * 3)
    lx = small_link(ab, root, 'prismatic', (1, 0, 0), [0, 0, 0]); lx.set_mass_and_inertia(1.0, sapien.Pose(), [0.01] * 3)
    ly = small_link(ab, lx, 'prismatic', (0, 1, 0), [0, 0, 0]); ly.set_mass_and_inertia(1.0, sapien.Pose(), [0.01] * 3)
    torso = small_link(ab, ly, 'revolute', (0, 0, 1), [0, 0, 0])
    torso.add_capsule_collision(sapien.Pose([0, 0, 0.9], [0.7071068, 0, -0.7071068, 0]), 0.18, 0.5, M)   # 지형 위로 떠 있다(구속)
    torso.set_mass_and_inertia(60.0, sapien.Pose([0, 0, 0.9]), [8, 8, 1])
    hands = []
    for side in (-1, 1):
        cur = torso
        for j, axis in enumerate(ARM_AXES):
            pos = [0, ARM['shoulder_y'] * side, ARM['shoulder_z']] if j == 0 else ([0, 0, -ARM['upper']] if j == 3 else ([0, 0, -ARM['fore']] if j == 4 else [0, 0, 0]))
            lb = small_link(ab, cur, 'revolute', axis, pos)
            if j == 2: lb.add_capsule_collision(sapien.Pose([0, 0, -ARM['upper'] / 2], [0.7071068, 0, -0.7071068, 0]), 0.04, ARM['upper'] / 2, M); lb.set_mass_and_inertia(2.0, sapien.Pose([0, 0, -0.15]), [0.02, 0.02, 0.002])
            elif j == 3: lb.add_capsule_collision(sapien.Pose([0, 0, -ARM['fore'] / 2], [0.7071068, 0, -0.7071068, 0]), 0.035, ARM['fore'] / 2, M); lb.set_mass_and_inertia(1.5, sapien.Pose([0, 0, -0.13]), [0.012, 0.012, 0.001])
            elif j == 5: lb.add_box_collision(sapien.Pose([0, 0, -0.04]), ARM['hand'], M); lb.set_mass_and_inertia(0.5, sapien.Pose([0, 0, -0.04]), [0.001] * 3)
            else: lb.set_mass_and_inertia(0.2, sapien.Pose(), [0.001] * 3)
            cur = lb
        hands.append(cur)
    ab.set_initial_pose(sapien.Pose([ax, ay, 0]))   # LinkBuilder.set_initial_pose는 조용히 무시된다(첫 판은 개체 8명이 모두 원점에 있었다)
    art = ab.build(fix_root_link=True)
    for l in art.links:
        for sh in l.collision_shapes: sh.set_collision_groups([2, 1, 0, 0])   # 개체 몸끼리는 부딪치지 않는다
    js = art.active_joints
    for j in js[:3]: j.set_drive_properties(0.0, 2000.0, 800.0)
    for j in js[3:]: j.set_drive_properties(150.0, 10.0, 80.0)
    hand_r = [l for l in art.links if l.name == ''][-1] if False else art.links[-1]
    agents.append((art, js))
    # 오른손(마지막 링크)이 돌 k를 쥔다: D6 구동, 힘 상한 있음
    e, c = awake[k]
    hp = art.links[-1].pose
    rel = hp.inv() * e.pose
    drv = scene.create_drive(art.links[-1], rel, c, sapien.Pose())
    for f in (drv.set_drive_property_x, drv.set_drive_property_y, drv.set_drive_property_z): f(2e5, 2e3, 2000.0)
    drv.set_drive_property_slerp(2e3, 20.0, 200.0)
    drv.set_drive_target(sapien.Pose())
for e, c in sleepers: c.put_to_sleep()
t_build = time.perf_counter() - t_build0
rng = np.random.default_rng(0)
t = 0.0


def control(t):
    for k, (art, js) in enumerate(agents):
        vx, vy, wz = torso_vel(k, t)
        js[0].set_drive_velocity_target(vx); js[1].set_drive_velocity_target(vy); js[2].set_drive_velocity_target(wz)
        n = 3
        for side in (-1, 1):
            for j in range(6):
                js[n].set_drive_target(arm_target(k, side, j, t)); n += 1


def kick(step):
    if step % int(0.25 / DT) == 0:
        for i in rng.choice(np.arange(8, 200), 10, replace=False):
            c = awake[i][1]; c.set_linear_velocity(np.array(c.linear_velocity) + [rng.uniform(-1, 1), rng.uniform(-1, 1), 1.0])


def read_contacts():
    out = []
    for cc in px.get_contacts():
        for p in cc.points: out.append((p.position, p.normal, p.impulse, p.separation))
    return out


for i in range(int(1.0 / DT)):
    control(t); px.step(); t += DT
tstep = tread = 0.0; ncon = []
nmeas = int(SIM / DT)
for i in range(nmeas):
    control(t); kick(i)
    t0 = time.perf_counter(); px.step(); t1 = time.perf_counter()
    cs = read_contacts(); t2 = time.perf_counter()
    tstep += t1 - t0; tread += t2 - t1; ncon.append(len(cs)); t += DT
asleep = sum(c.is_sleeping for e, c in sleepers)
pos = np.array([e.pose.p for e, c in awake])
row = dict(dt=DT, workers=NW, sim_s=SIM, build_s=t_build, ms_step=tstep / nmeas * 1e3, ms_contact_read=tread / nmeas * 1e3,
           rtf_physics_plus_read=SIM / (tstep + tread), rtf_physics_only=SIM / tstep, contact_points_mean=float(np.mean(ncon)), sleepers_asleep=int(asleep),
           awake_below_ground=int((pos[:, 2] < -0.05).sum()), nan=bool(np.isnan(pos).any()), ok=bool(SIM / (tstep + tread) >= 4.0))
save(f'p03_{DT}_{NW}', [row], criteria='RTF>=4 (rigid only + contact read, no sensors)')
