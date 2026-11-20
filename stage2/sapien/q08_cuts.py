"""질문 8: 평면 절단 가공 100회(remove_entity + 볼록 메시 엔티티 추가), 그 뒤 저장 -> 복원.
기준: 모든 핸들이 엔진 물체로 풀림(E). 질량 합 상대 1e-9(A). 복원한 상태가 저장한 상태와 비트 동일(A).
복원: PhysxCpuSystem.pack()은 상태만 담는다. 장면은 우리 기록으로 같은 순서로 다시 만들고 unpack한다(직접 구현할 절차)."""
from common import *
from scenes import *
import manifold3d as m3

DT = 0.002
DET = '--det' in sys.argv
rng = np.random.default_rng(0)


def qmat(q):
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def new_scene():
    scene, px = make(DT, det=DET)
    scene.add_ground(0, render=False, material=mat(MU))
    return scene, px


def make_entity(scene, Vl, pos):
    c = physx.PhysxRigidDynamicComponent()
    sh = physx.PhysxCollisionShapeConvexMesh(Vl.astype(np.float32), np.ones(3, np.float32), mat(MU)); sh.set_density(RHO)
    c.attach(sh)
    e = sapien.Entity(); e.add_component(c); e.set_pose(sapien.Pose(pos)); scene.add_entity(e)
    return e, c


scene, px = new_scene()
pieces, order = {}, []      # 핸들 -> [엔티티, 컴포넌트, 몸 기준 꼭짓점(배정밀도), 부피]; order = 추가 순서
nxt = [0]


def add_piece(Vw):
    man = m3.Manifold.hull_points(Vw); me = man.to_mesh64(); V = me.vert_properties[:, :3]; T = me.tri_verts
    a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    vs = np.einsum('ij,ij->i', a, np.cross(b, c)) / 6.0
    cm = ((a + b + c) / 4.0 * vs[:, None]).sum(0) / vs.sum()
    e, comp = make_entity(scene, V - cm, cm)
    h = f'p{nxt[0]}'; nxt[0] += 1
    pieces[h] = [e, comp, V - cm, man.volume(), cm]; order.append(h)
    return h


h0 = add_piece(np.array(stone_points(0, 0.1, 40)) + [0, 0, 0.08])
for _ in range(500): px.step()
V0 = pieces[h0][3]
cut_ms = []
for k in range(100):
    h = max(pieces, key=lambda x: pieces[x][3])
    e, comp, Vl, vol, _ = pieces[h]
    P = e.pose; p = np.array(P.p, float); qd = np.array(P.q, float); R = qmat(qd / np.linalg.norm(qd))   # 단정밀도 자세를 배정밀도로 정규화(첫 판은 이것이 없어 장부가 1.3e-7 어긋났다)
    v, w = np.array(comp.linear_velocity, float), np.array(comp.angular_velocity, float)
    t0 = time.perf_counter()
    Vw = Vl @ R.T + p
    nrm = rng.normal(size=3); nrm /= np.linalg.norm(nrm)
    A, B = m3.Manifold.hull_points(Vw).split_by_plane(nrm.tolist(), float(nrm @ p))
    scene.remove_entity(e); del pieces[h]; order.remove(h)
    for part in (A, B):
        if part.is_empty(): continue
        hn = add_piece(part.to_mesh64().vert_properties[:, :3])
        r = np.array(pieces[hn][0].pose.p, float) - p
        pieces[hn][1].set_linear_velocity(v + np.cross(w, r)); pieces[hn][1].set_angular_velocity(w)
    cut_ms.append((time.perf_counter() - t0) * 1e3)
    for _ in range(25): px.step()

resolved = all(pieces[h][0].scene is not None and pieces[h][1].mass > 0 for h in pieces)
mass_ours = sum(v[3] for v in pieces.values()) * RHO
mass_eng = float(sum(v[1].mass for v in pieces.values()))
for _ in range(500): px.step()
blob = px.pack()
ref_state = [(np.array(pieces[h][0].pose.p), np.array(pieces[h][0].pose.q)) for h in order]
rows = [dict(cuts=100, pieces=len(pieces), handles_resolved=resolved, cut_ms_median=float(np.median(cut_ms)), cut_ms_max=float(np.max(cut_ms)),
             mass_rel_err_ours=abs(mass_ours / (V0 * RHO) - 1), mass_rel_err_engine=abs(mass_eng / (V0 * RHO) - 1), pack_bytes=len(blob))]
# 연속 실행(기준)
for _ in range(500): px.step()
ref = np.array([np.concatenate([pieces[h][0].pose.p, pieces[h][0].pose.q]) for h in order])
# 복원 A: 같은 장면 객체에 unpack(되돌리기)
px.unpack(blob)
same_restore = all(np.array_equal(pieces[h][0].pose.p, ref_state[i][0]) for i, h in enumerate(order))
for _ in range(500): px.step()
a = np.array([np.concatenate([pieces[h][0].pose.p, pieces[h][0].pose.q]) for h in order])
rows.append(dict(restore='unpack_same_scene', restored_bitwise=bool(same_restore), continued_500_bitwise=bool(np.array_equal(a, ref)), max_abs_diff=float(np.abs(a - ref).max())))
# 복원 B: 새 장면을 우리 기록으로 같은 순서로 다시 만든 뒤 unpack
recs = [(pieces[h][2], pieces[h][4]) for h in order]
scene, px = new_scene()
ents = [make_entity(scene, Vl, cm) for Vl, cm in recs]
px.unpack(blob)
same_restore = all(np.array_equal(ents[i][0].pose.p, ref_state[i][0]) for i in range(len(order)))
for _ in range(500): px.step()
b = np.array([np.concatenate([e.pose.p, e.pose.q]) for e, c in ents])
rows.append(dict(restore='rebuild_from_records_then_unpack', restored_bitwise=bool(same_restore), continued_500_bitwise=bool(np.array_equal(b, ref)), max_abs_diff=float(np.abs(b - ref).max())))
rows[0]['ok'] = bool(resolved and rows[0]['mass_rel_err_ours'] <= 1e-9 and any(r.get('continued_500_bitwise') for r in rows[1:]))
save('q08_cuts' + ('_det' if DET else ''), rows, dt=DT, enhanced_determinism=DET)
