"""질문 8: 평면 절단으로 물체 하나를 둘로 바꾸는 가공 100회(mjSpec delete/add + recompile), 그 뒤 저장 -> 복원.
기준: 모든 핸들이 엔진 물체로 풀림(E). 질량 합 상대 1e-9(A). 복원한 상태가 저장한 상태와 비트 동일(A).
장부는 우리 쪽(manifold3d 배정밀도 부피)과 엔진 쪽(body_mass) 둘 다 잰다."""
from common import *
from scenes import *
import manifold3d as m3

DT = 0.002
rng = np.random.default_rng(0)
G_ = mujoco.mjtGeom


def quat2mat(q):
    R = np.zeros(9); mujoco.mju_quat2Mat(R, np.asarray(q, float)); return R.reshape(3, 3)


s = mujoco.MjSpec(); s.option.timestep = DT
s.option.cone = mujoco.mjtCone.mjCONE_ELLIPTIC; s.option.impratio = 100
s.worldbody.add_geom(type=G_.mjGEOM_PLANE, size=[0, 0, 1], friction=[MU, 0.005, 0.0001])
pieces = {}     # 핸들 -> (몸 기준 꼭짓점(배정밀도), 부피)
nxt = [0]


def add_piece(verts_world, v_lin, w_world):
    man = m3.Manifold.hull_points(verts_world)
    me = man.to_mesh64(); V = me.vert_properties[:, :3]
    # 질량 중심을 몸 원점으로(MuJoCo도 메시를 질량 중심으로 옮긴다)
    tm_c = np.array([0.0, 0, 0]); vol = man.volume()
    T = me.tri_verts; a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    vs = np.einsum('ij,ij->i', a, np.cross(b, c)) / 6.0
    tm_c = ((a + b + c) / 4.0 * vs[:, None]).sum(0) / vs.sum()
    h = f'p{nxt[0]}'; nxt[0] += 1
    s.add_mesh(name='m' + h, uservert=(V - tm_c).flatten())
    body = s.worldbody.add_body(name=h, pos=tm_c)
    body.add_freejoint()
    body.add_geom(type=G_.mjGEOM_MESH, meshname='m' + h, density=RHO, friction=[MU, 0.005, 0.0001], solref=[2 * DT, 1])
    pieces[h] = (V - tm_c, vol, v_lin, w_world)
    return h


h0 = add_piece(np.array(stone_points(0, 0.1, 40)) + [0, 0, 0.08], np.zeros(3), np.zeros(3))
m = s.compile(); d = mujoco.MjData(m)
for _ in range(500): mujoco.mj_step(m, d)
V0 = pieces[h0][1]
rows, cut_ms = [], []
for k in range(100):
    # 가장 큰 조각을 질량 중심을 지나는 무작위 평면으로 자른다
    h = max(pieces, key=lambda x: pieces[x][1])
    bid = m.body(h).id; jq = m.jnt_qposadr[m.body_jntadr[bid]]; jv = m.jnt_dofadr[m.body_jntadr[bid]]
    p, q = d.qpos[jq:jq + 3].copy(), d.qpos[jq + 3:jq + 7].copy(); R = quat2mat(q)
    v, w = d.qvel[jv:jv + 3].copy(), R @ d.qvel[jv + 3:jv + 6]
    t0 = time.perf_counter()
    Vw = pieces[h][0] @ R.T + p
    nrm = rng.normal(size=3); nrm /= np.linalg.norm(nrm)
    A, B = m3.Manifold.hull_points(Vw).split_by_plane(nrm.tolist(), float(nrm @ p))
    s.delete(s.body(h)); s.delete(s.mesh('m' + h)); del pieces[h]
    new = []
    for part in (A, B):
        if part.is_empty(): continue
        Vp = part.to_mesh64().vert_properties[:, :3]
        new.append(add_piece(Vp, None, None))
    m, d = s.recompile(m, d)
    for hn in new:   # 속도 계승: v + w x r
        bid = m.body(hn).id; jq = m.jnt_qposadr[m.body_jntadr[bid]]; jv = m.jnt_dofadr[m.body_jntadr[bid]]
        r = d.qpos[jq:jq + 3] - p
        d.qvel[jv:jv + 3] = v + np.cross(w, r); d.qvel[jv + 3:jv + 6] = w
    cut_ms.append((time.perf_counter() - t0) * 1e3)
    for _ in range(25): mujoco.mj_step(m, d)

resolved = all(m.body(h).id >= 0 for h in pieces)
mass_ours = sum(v[1] for v in pieces.values()) * RHO
mass_eng = float(sum(m.body_mass[m.body(h).id] for h in pieces))
for _ in range(500): mujoco.mj_step(m, d)
# 저장 -> 복원 세 가지 길: (xml) spec.to_xml, (mjb) 이진 모델 mj_saveModel, (records) 우리 기록(배정밀도 꼭짓점·삽입 순서)으로 spec을 다시 만든다.
sig = int(mujoco.mjtState.mjSTATE_INTEGRATION)
st = np.zeros(mujoco.mj_stateSize(m, sig)); mujoco.mj_getState(m, d, st, sig)
import tempfile
mjb = os.path.join(tempfile.mkdtemp(), 'm.mjb'); mujoco.mj_saveModel(m, mjb)


def rebuild_from_records():
    s2 = mujoco.MjSpec(); s2.option.timestep = DT
    s2.option.cone = mujoco.mjtCone.mjCONE_ELLIPTIC; s2.option.impratio = 100
    s2.worldbody.add_geom(type=G_.mjGEOM_PLANE, size=[0, 0, 1], friction=[MU, 0.005, 0.0001])
    for b in s.worldbody.bodies:      # 현재 spec의 몸 순서 = 엔진의 몸 순서
        h = b.name; Vl = pieces[h][0]
        s2.add_mesh(name='m' + h, uservert=Vl.flatten())
        nb = s2.worldbody.add_body(name=h, pos=b.pos); nb.add_freejoint()
        nb.add_geom(type=G_.mjGEOM_MESH, meshname='m' + h, density=RHO, friction=[MU, 0.005, 0.0001], solref=[2 * DT, 1])
    return s2.compile()


ways = {'xml': lambda: mujoco.MjModel.from_xml_string(s.to_xml()), 'mjb': lambda: mujoco.MjModel.from_binary_path(mjb), 'records': rebuild_from_records}
ref = mujoco.MjData(m); mujoco.mj_setState(m, ref, st, sig)
for _ in range(500): mujoco.mj_step(m, ref)
for way, fn in ways.items():
    m2 = fn(); d2 = mujoco.MjData(m2)
    mujoco.mj_setState(m2, d2, st, sig)
    diff_fields = [f for f in ('body_mass', 'body_inertia', 'body_ipos', 'body_iquat', 'mesh_vert', 'geom_size', 'geom_pos', 'geom_quat', 'geom_rbound') if not np.array_equal(getattr(m2, f), getattr(m, f))]
    restored = bool(np.array_equal(d2.qpos, st[1:1 + m.nq]))
    for _ in range(500): mujoco.mj_step(m2, d2)
    cont = bool(np.array_equal(d2.qpos, ref.qpos) and np.array_equal(d2.qvel, ref.qvel))
    rows.append(dict(restore=way, model_fields_differ=diff_fields, restored_bitwise=restored, continued_500_bitwise=cont, max_abs_diff_after_500=float(np.abs(d2.qpos - ref.qpos).max())))
rows.insert(0, dict(cuts=100, pieces=len(pieces), handles_resolved=resolved, cut_ms_median=float(np.median(cut_ms)), cut_ms_max=float(np.max(cut_ms)),
                    mass_rel_err_ours=abs(mass_ours / (V0 * RHO) - 1), mass_rel_err_engine=abs(mass_eng / (V0 * RHO) - 1), nan=bool(np.isnan(d.qpos).any()),
                    ok=bool(resolved and abs(mass_ours / (V0 * RHO) - 1) <= 1e-9 and any(r['continued_500_bitwise'] for r in rows))))
save('q08_cuts', rows, dt=DT, note='restore rows: xml / mjb / records')
