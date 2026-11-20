"""S02(1.4절): 땅에 놓인 볼록 몸돌을 자유 망치돌로 친다. 접촉이 끝나면(또는 10 ms) 법선 충격량 합 J, 평균 접촉점, 몸돌 안쪽 법선, 망치 속도 방향으로
s02_model.split을 부르고, 몸돌을 지우고 조각·몸돌을 새 볼록 엔티티로 등록한다(속도 계승). 분리 뒤 0.5초 동안 NaN과 역학 에너지 증가를 본다."""
from common import *
from scenes import *
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import s02_model as S
import manifold3d as m3

DT = 0.002


def qmat(q):
    w, x, y, z = np.asarray(q, float) / np.linalg.norm(q)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def centered(Vw):
    man = m3.Manifold.hull_points(Vw); me = man.to_mesh64(); V = me.vert_properties[:, :3]; T = me.tri_verts
    a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    vs = np.einsum('ij,ij->i', a, np.cross(b, c)) / 6.0
    cm = ((a + b + c) / 4.0 * vs[:, None]).sum(0) / vs.sum()
    return V - cm, cm, man.volume()


def add(scene, Vl, pos):
    c = physx.PhysxRigidDynamicComponent()
    sh = physx.PhysxCollisionShapeConvexMesh(Vl.astype(np.float32), np.ones(3, np.float32), mat(MU)); sh.set_density(RHO); c.attach(sh)
    e = sapien.Entity(); e.add_component(c); e.set_pose(sapien.Pose(pos)); scene.add_entity(e)
    return e, c


def energy(bodies):
    E = 0.0
    for e, c in bodies:
        v = np.array(c.linear_velocity, float); w = np.array(c.angular_velocity, float)
        cm = e.pose * c.cmass_local_pose; wl = qmat(cm.q).T @ w
        E += 0.5 * c.mass * v @ v + 0.5 * float(np.dot(np.array(c.inertia, float), wl * wl)) + c.mass * 9.81 * float(cm.p[2])
    return E


def run(speed, angle, spot):
    scene, px = make(DT)
    scene.add_ground(0, render=False, material=mat(MU))
    Vc0 = np.array(stone_points(0, 0.1, 30)); Vl, cm, vol0 = centered(Vc0)
    Vl_c = Vl; lo = Vl[:, 2].min()
    core = add(scene, Vl, [0, 0, -lo + 0.001])
    for _ in range(int(0.5 / DT)): px.step()
    R = qmat(core[0].pose.q); W = Vl @ R.T + np.array(core[0].pose.p, float)
    tgt = W[np.argmax(W[:, 2])] if spot == 'top' else W[np.argmax(W[:, 0] + 0.3 * W[:, 2])]   # 꼭대기 / 옆 모서리(첫 판은 두 점이 같은 꼭짓점이었다)
    d = np.array([np.sin(angle), 0, -np.cos(angle)])
    Vh, _, _ = centered(np.array(stone_points(5, 0.07, 30)))
    hl = Vh[np.argmax(Vh @ d)]                                    # 망치의 앞 끝
    ham = add(scene, Vh, tgt - hl - d * 0.05)
    ham[1].set_linear_velocity(d * speed)
    J, pts, nrm, v_pre, t_first, t = 0.0, [], [], None, None, 0.0
    while t < 0.2:
        vh_prev = np.array(ham[1].linear_velocity, float)
        px.step(); t += DT
        Js = 0.0
        for cc in px.get_contacts():
            if {b.entity for b in cc.bodies} == {ham[0], core[0]}:
                for pt in cc.points:
                    ji = abs(float(np.dot(pt.impulse, pt.normal)))
                    if ji <= 0: continue          # 접촉 오프셋 안의 예측 접촉(충격량 0)은 세지 않는다(첫 판은 여기서 창을 시작했다)
                    n = np.array(pt.normal, float); pp = np.array(pt.position, float)
                    if n @ (np.array(core[0].pose.p, float) - pp) < 0: n = -n
                    Js += ji; pts.append(pp); nrm.append(n)
        if Js > 0 and t_first is None: t_first, v_pre = t, vh_prev
        J += Js
        if t_first is not None and (Js == 0 or t - t_first >= 0.020): break
    if t_first is None: return dict(speed=speed, angle=angle, spot=spot, hit=False)
    p, n_in = np.mean(pts, 0), np.mean(nrm, 0); n_in /= np.linalg.norm(n_in)
    R = qmat(core[0].pose.q); W = Vl @ R.T + np.array(core[0].pose.p, float)
    t0 = time.perf_counter()
    res = S.split(W, p, n_in, v_pre / np.linalg.norm(v_pre), J)
    row = dict(speed=speed, angle=angle, spot=spot, hit=True, J=J, contact_ms=(t - t_first) * 1e3 + DT * 1e3, broke=res is not None)
    if res is None:
        return row
    fv, cv, vf, vc, vb, m = res
    v_core = np.array(core[0][1].linear_velocity if False else core[1].linear_velocity, float); w_core = np.array(core[1].angular_velocity, float); c_core = np.array((core[0].pose * core[1].cmass_local_pose).p, float)
    E_before = energy([core, ham])
    scene.remove_entity(core[0])
    pieces = []
    for Vw in (fv, cv):
        Vl2, cm2, _ = centered(Vw)
        e, c = add(scene, Vl2, cm2)
        c.set_linear_velocity(v_core + np.cross(w_core, cm2 - c_core)); c.set_angular_velocity(w_core)
        pieces.append((e, c))
    ms = (time.perf_counter() - t0) * 1e3
    E_split = energy(pieces + [ham])
    Emax, nan = E_split, False
    for _ in range(int(0.5 / DT)):
        px.step(); E = energy(pieces + [ham]); Emax = max(Emax, E)
        if np.isnan(E): nan = True; break
    row.update(flake_vol_cm3=vf * 1e6, core_vol_cm3=vc * 1e6, vol_rel_err=abs((vf + vc) / vb - 1), plane_normal=m.tolist(), ms_event=ms,
               E_jump_at_split_J=E_split - E_before, E_gain_after_J=Emax - E_split, E_ref_J=E_split, nan=nan)
    return row


rows = [run(sp, an, spot) for spot in ('top', 'edge') for an in (0.0, 0.5) for sp in (1.0, 3.0, 5.0)]
broken = [r for r in rows if r.get('broke')]
# 조건 의존: 깨진 경우끼리 부피 10% 또는 법선 5도 넘게 다른 쌍의 비율
diff_pairs = tot_pairs = 0
for i in range(len(broken)):
    for j in range(i + 1, len(broken)):
        a, b = broken[i], broken[j]; tot_pairs += 1
        dv = abs(a['flake_vol_cm3'] / b['flake_vol_cm3'] - 1); dn = np.degrees(np.arccos(np.clip(np.dot(a['plane_normal'], b['plane_normal']), -1, 1)))
        diff_pairs += (dv > 0.10 or dn > 5)
summary = dict(summary=True, n_broken=len(broken), n_intact=len([r for r in rows if r.get('hit') and not r.get('broke')]), distinct_pairs=diff_pairs, pairs=tot_pairs,
               max_vol_err=max([r['vol_rel_err'] for r in broken], default=None), max_ms=max([r['ms_event'] for r in broken], default=None),
               max_E_gain_rel=max([max(0, r['E_gain_after_J']) / abs(r['E_ref_J']) for r in broken], default=None), any_nan=any(r.get('nan') for r in broken))
rows.append(summary)
save('s02_strike', rows, dt=DT, J_c=S.J_C)
