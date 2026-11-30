"""EXP01 석기(REQUIREMENTS 4절): 돌을 쳐서 날이 있는 조각을 만들고, 그 조각으로 다른 재료를 자른다.
개체 하나가 작업대 앞에 선다. 오른손에 망치돌(화강암), 작업대 위에 몸돌(부싯돌)과 나무 막대(양옆 낮은 턱이 막는다).
스크립트 제어기는 B 명령만 낸다(puppet). 결과(깨짐, 조각 모양, 잘림)는 S02·S04 모델이 실제 접촉에서 계산한다.
동작은 생성기다(제어 틱마다 yield): 시험은 바로 돌리고(step), 관찰자는 Runner의 driver로 돌린다(bench/exp_view.py)."""
import numpy as np
from ..w_world.world import World
from ..i_interface.puppet import Puppet, axis_angle, qmul
from ..i_interface import body_spec as bs
from ..o_optics.scene import quat_mat
from ..s_solids.section import max_dim, edges
from ..s_solids.cutting import tool_contact
from .common import prism, cobble, strike, lowest_point

TOP = 0.85                                      # 작업대 윗면(어깨 1.35 m에서 손이 0.4 m 앞까지 닿는 높이)
BENCH = (0.22, 0.74, -0.45, 0.10)               # x0 x1 y0 y1
CORE_AT = np.array([0.40, -0.20]); STICK_AT = np.array([0.30, 0.02])    # 막대(몸돌에서 튀는 조각을 피해 떨어뜨린다)
HANDS_UP = [np.array([0.25, 0.25, 0.30]), np.array([0.25, -0.25, 0.30])]   # 걸을 때 손(몸통 기준): 작업대 위로
HOME = (0.0, -0.05, 0.0)
CLEAR = 0.015                                   # 날이 손보다 이만큼 아래로 나와야 한다(막대 두께 6 mm + 손목 자세 오차)


def build(seed=0, threads=4):
    w = World(seed=seed, threads=threads); rng = np.random.default_rng(seed + 3)
    k = w.add_agent(*HOME)
    x0, x1, y0, y1 = BENCH
    w.add_object('wood', 'box', [(x1 - x0) / 2, (y1 - y0) / 2, TOP / 2], [(x0 + x1) / 2, (y0 + y1) / 2, TOP / 2], static=True)
    for cx, cy, hx, hy in (((x0 + x1) / 2, y0 + 0.004, (x1 - x0) / 2, 0.004), ((x0 + x1) / 2, y1 - 0.004, (x1 - x0) / 2, 0.004),
                           (x0 + 0.004, (y0 + y1) / 2, 0.004, (y1 - y0) / 2), (x1 - 0.004, (y0 + y1) / 2, 0.004, (y1 - y0) / 2)):
        w.add_object('wood', 'box', [hx, hy, 0.0125], [cx, cy, TOP + 0.0125], static=True)   # 낮은 테두리(2.5 cm): 튄 조각이 떨어지지 않게
    core = w.add_object('flint', 'hull', prism((0.05, 0.04), (0.09, 0.07), 0.045, rng, 0.002), [*CORE_AT, TOP + 0.001])
    # 나무 널(4 cm(y) × 0.6 cm(x) × 14 cm)를 작업대 위 소켓(정적 블록 넷, 깊이 8 cm)에 세운다. 날은 옆(−x)에서 수평으로 댄다
    SX, SY, SH = 0.006, 0.04, 0.14
    for cx, cy, hx, hy in ((STICK_AT[0] - SX / 2 - 0.0055, STICK_AT[1], 0.005, SY / 2 + 0.01), (STICK_AT[0] + SX / 2 + 0.0055, STICK_AT[1], 0.005, SY / 2 + 0.01),
                           (STICK_AT[0], STICK_AT[1] - SY / 2 - 0.0055, SX / 2 + 0.0005, 0.005), (STICK_AT[0], STICK_AT[1] + SY / 2 + 0.0055, SX / 2 + 0.0005, 0.005)):
        w.add_object('wood', 'box', [hx, hy, 0.04], [cx, cy, TOP + 0.04], static=True)
    stick = w.add_object('wood', 'hull', prism((SX, SY), (SX, SY), SH), [*STICK_AT, TOP + 0.0005])
    p = Puppet(w, k); x, q, _ = p.hand_pose(1)
    ham = w.add_object('granite', 'hull', cobble(rng, 0.05, n=300), x + [0, 0, -bs.HAND['half'][2] - 0.042], sleep_allowed=False)
    w.core.grip(k, 1)
    sc = dict(world=w, puppet=p, k=k, core=core, ham=ham, stick=stick, core_dim=max_dim(w.geom.get(core)['V']), log=[])
    step(sc, p.wait(0.8))
    return sc


def step(sc, script, on_tick=None):
    w, p = sc['world'], sc['puppet']
    for _ in script:
        w.control_tick(p.apply()[None])
        if on_tick: on_tick()


def knap(sc, rec, speed=5.0, inset=0.012, along=0.0, d=(0, 0, -1), on_tick=None):
    """몸돌 윗면의 +x 모서리 안쪽 inset, 가운데에서 y로 along 떨어진 곳을 친다. 첫 망치–몸돌 충돌의 맞은 점·접근 속도·에너지와 결과 조각을 rec에 적는다."""
    w, p = sc['world'], sc['puppet']
    V, _ = w.mesh_world(sc['core']); c = V.mean(0); tgt = np.array([V[:, 0].max() - inset, c[1] + along, V[:, 2].max()])
    hb, cb = w.objects[sc['ham']]['body'], w.objects[sc['core']]['body']
    n_obj = len(w.objects)
    rec.update(v_n=None, hit=None, E=None, released=False)
    for _ in strike(p, 1, lowest_point(w, sc['ham']), tgt, d=d, speed=speed):
        yield
        for r in (np.concatenate(w.events['impact']) if w.events['impact'] else []):
            if rec['v_n'] is None and {int(r[2]), int(r[3])} == {hb, cb}:
                rec.update(v_n=float(r[10]), hit=r[4:7].tolist(), E=0.5 * w.reduced_mass(hb, cb) * r[10] ** 2)
        for r in (np.concatenate(w.events['release']) if w.events['release'] else []):
            if int(r[3]) == hb: rec['released'] = True
        if on_tick: on_tick()
    rec['pieces'] = [o for o in range(n_obj, len(w.objects)) if w.objects[o]['material'] == 'flint' and w.objects[o]['body'] is not None]


def usable(w, obj, margin=0.04, clear_r=0.08):
    """쓸 만한 조각인가(계획: 정답을 읽는다): 평평하게 누웠고(가장 얇은 축이 거의 수직), 작업대 테두리에서 margin 넘게 떨어졌고,
    둘레 clear_r 안에 다른 물체가 없고(손이 내려갈 자리), 옆으로 쥘 수 있는 날(choose_edge)이 있다."""
    V, _ = w.mesh_world(obj); X = V - V.mean(0); thin = np.linalg.eigh(X.T @ X)[1][:, 0]
    x0, x1, y0, y1 = BENCH; c = V.mean(0)
    inside = x0 + margin < c[0] < x1 - margin and y0 + margin < c[1] < y1 - margin and abs(c[2] - TOP) < 0.03
    clear = all(np.hypot(*(w.mesh_world(o)[0][:, :2] - c[:2]).T).min() > clear_r for o, v in w.objects.items()
                if o != obj and v['body'] is not None and not v.get('static'))
    return abs(thin[2]) > 0.8 and inside and clear and choose_edge(w, obj) is not None


def knap_until_flake(sc, rec, tries=10, speed=5.0):
    """쓸 만한 조각(D9 이상)이 나올 때까지 모서리 안쪽 여러 곳을 친다(사람도 여러 번 떼고 좋은 조각을 고른다). rec['flake']."""
    w = sc['world']; rec['flake'] = None; made = []
    for i in range(tries):
        yield from knap(sc, rec, speed=speed, inset=0.006 + 0.003 * (i % 4), along=0.015 * ((i // 4) % 3 - 1))
        made += rec['pieces']; rec['strikes'] = i + 1
        yield from sc['puppet'].wait(1.0)                       # 조각이 멈출 때까지
        ok = [o for o in made if w.objects[o]['body'] is not None and usable(w, o)]
        if ok:
            rec['flake'] = max(ok, key=lambda o: w.ledger[('object', o)]); rec['flakes'] = made; return
    rec['flakes'] = made


def stand_for(xy):
    """작업대 위 점 xy를 오른손이 0.4 m 안에서 집을 수 있는 선 자리(몸통 x, y, yaw)와 돌아가는 길(모서리 바깥)."""
    x0, x1, y0, y1 = BENCH; c = 0.45
    sides = [((xy[0] - x0), (x0 - 0.22, xy[1] + 0.22, 0.0)), ((x1 - xy[0]), (x1 + 0.22, xy[1] - 0.22, np.pi)),
             ((xy[1] - y0), (xy[0] - 0.22, y0 - 0.22, np.pi / 2)), ((y1 - xy[1]), (xy[0] + 0.22, y1 + 0.22, -np.pi / 2))]
    depth, spot = min(sides, key=lambda s: s[0])
    return spot, depth


def route(p, spot):
    """지금 자리에서 작업대 바깥 모서리를 돌아 spot으로(L1 걷기)."""
    x0, x1, y0, y1 = BENCH; m = 0.45
    c, _ = p.torso(); here = c[:2]
    corners = [(x0 - m, y0 - m), (x1 + m, y0 - m), (x1 + m, y1 + m), (x0 - m, y1 + m)]
    def side(pt):                              # 작업대 바깥 어느 쪽인가: 0 −x, 1 +x, 2 −y, 3 +y
        if pt[0] < x0 - 0.1: return 0
        if pt[0] > x1 + 0.1: return 1
        return 2 if pt[1] < (y0 + y1) / 2 else 3
    s0, s1 = side(here), side(spot[:2])
    order = {(0, 2): [0], (2, 0): [0], (2, 1): [1], (1, 2): [1], (1, 3): [2], (3, 1): [2], (3, 0): [3], (0, 3): [3],
             (0, 1): [0, 1], (1, 0): [1, 0], (2, 3): [1, 2], (3, 2): [2, 1]}.get((s0, s1), [])
    c, qt = p.torso(); R = quat_mat(np.asarray(qt)[None])[0]
    for h in range(2):
        if p.held(h) is None: p.set_hand(h, c + R @ HANDS_UP[h], q_world=qt)
        else: x, q, _ = p.hand_pose(h); p.set_hand(h, c + R @ HANDS_UP[h], q_world=q)
    yield from p.wait(0.5)
    for i in order:
        cx, cy = corners[i]; yield from p.walk_to(cx, cy, spot[2])
    yield from p.walk_to(*spot)


def choose_edge(w, obj, span=0.025):
    """놓인 물체(조각)의 모서리 가운데 길이 span 이상, 바깥쪽 이등분선이 거의 수평이고(위에서 쥐면 날이 손 옆으로 나온다)
    쐐기각이 가장 작은 것(물체 좌표 꼭짓점 번호 i, j). 계획이라 정답 형상을 읽는다."""
    import trimesh
    Vw, _ = w.mesh_world(obj); g = w.geom.get(obj); tm = trimesh.Trimesh(Vw, g['F'], process=False)
    best = None
    for (f1, f2), (i, j), ang in zip(tm.face_adjacency, tm.face_adjacency_edges, tm.face_adjacency_angles):
        bis = tm.face_normals[f1] + tm.face_normals[f2]; bis /= np.linalg.norm(bis) + 1e-12
        if np.linalg.norm(Vw[j] - Vw[i]) >= span and abs(bis[2]) < 0.35 and (best is None or ang > best[0]): best = (ang, (int(i), int(j)))
    return None if best is None else best[1]


def pick(sc, rec, obj, h=1, edge=None, overlap=0.015, at_top=False):
    """오른손 손바닥(손 끝 면)을 물체 위에 내려 쥔다. edge(물체 꼭짓점 번호 쌍)를 주면 그 모서리 반대쪽 overlap만 손바닥 가장자리로
    눌러 쥐어 모서리가 손 옆으로 나오게 한다(손가락이 없는 손으로 날을 내미는 방법). 손 x축은 날과 나란하다.
    at_top: 가운데 대신 가장 높은 끝(1 cm 안 꼭짓점 평균)을 쥔다."""
    w, p = sc['world'], sc['puppet']
    V, _ = w.mesh_world(obj); c = V.mean(0); top = V[:, 2].max()
    qd = np.asarray(p.torso()[1], float); xy = c[:2]
    if at_top: xy = V[V[:, 2] > top - 0.01, :2].mean(0)                     # 비스듬히 기댄 물체: 가장 높은 끝을 쥔다
    if edge is not None:
        a, b = V[edge[0], :2], V[edge[1], :2]; e = (b - a) / np.linalg.norm(b - a); mid = (a + b) / 2
        u = np.array([-e[1], e[0]])
        if u @ (mid - c[:2]) < 0: u = -u                                  # u: 물체 안쪽에서 날 쪽
        t = (V[:, :2] - mid) @ u; width = -t.min(); hy = bs.HAND['half'][1]
        xy = mid + u * (-width + overlap - hy)
        if (e[0] * u[1] - e[1] * u[0]) > 0: e = -e                         # 손 y = −u, 손 z = x × y가 위를 보게
        qd = mat_quat(np.stack([[*e, 0], [*(-u), 0], [0, 0, 1.0]], 1))
    yield from p.goto(h, [xy[0], xy[1], top + bs.HAND['half'][2] + 0.06], q=qd, T=0.8)
    # 내려가면서 틱마다 쥐기를 시도한다: 손바닥이 쥐기 거리(5 mm) 안에 들면 누르기 전에 쥔다(날을 내밀 때 조각이 기울지 않게)
    x0 = np.array([xy[0], xy[1], top + bs.HAND['half'][2] + 0.06]); n = 120
    for i in range(1, n + 1):
        p.set_hand(h, x0 - [0, 0, 0.075 * i / n], [0, 0, -0.075 / (n * 0.01)], qd); p.grip(h); yield
        if p.held(h) == w.objects[obj]['body']: break
        if p.held(h) is not None: p.release(h)                          # 다른 물체를 쥐었다: 놓고 계속 내려간다
    p.hold(h); yield from p.wait(0.1)
    rec['picked'] = p.held(h) == w.objects[obj]['body']


def quat_from_yaw_down(p):
    """손 끝(손바닥 면)이 아래를 보는 손 자세: 몸통 yaw만 따른다."""
    return np.asarray(p.torso()[1], float)


def put_down(sc, h, xy):
    w, p = sc['world'], sc['puppet']; _, q, _ = p.hand_pose(h)
    yield from p.goto(h, [xy[0], xy[1], TOP + 0.25], q=q, T=0.6)
    p.release(h); yield from p.wait(1.0)


def frame_rot(a, b, c, d):
    """a → c, b → d(단위 벡터, a ⊥ b, c ⊥ d)로 보내는 회전 행렬."""
    A = np.stack([a, b, np.cross(a, b)], 1); C = np.stack([c, d, np.cross(c, d)], 1)
    return C @ A.T


def mat_quat(R):
    from scipy.spatial.transform import Rotation
    x, y, z, w_ = Rotation.from_matrix(R).as_quat(); return np.array([w_, x, y, z])


def sharpest_pose(w, obj, hand_x, hand_q, saw_dir, span=0.025, only=None):
    """쥔 조각의 모서리 가운데 길이 span 이상이고 가장 예리한(쐐기각 최소) 것을 골라, 두 면 법선의 이등분선이 아래(−z)로,
    모서리가 saw_dir로 가게 하는 손 자세(계획이라 정답 형상을 읽는다). 조각의 가장 낮은 점이 손보다 15 mm 넘게 아래여야 한다.
    반환 (날 단면 넓이, 손 자세) 또는 None."""
    import trimesh
    R0 = quat_mat(np.asarray(hand_q)[None])[0]
    Vh = (w.mesh_world(obj)[0] - hand_x) @ R0                       # 손 좌표
    tm = trimesh.Trimesh(Vh, w.geom.get(obj)['F'], process=False); E = edges(tm.faces)
    corners = np.array([[sx, sy, sz] for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]) * np.array(bs.HAND['half'])
    sd = np.asarray(saw_dir, float); best = None
    for (f1, f2), (i, j), ang in zip(tm.face_adjacency, tm.face_adjacency_edges, tm.face_adjacency_angles):
        e = Vh[j] - Vh[i]; L = np.linalg.norm(e)
        if L < span or (only is not None and {int(i), int(j)} != set(only)): continue
        e /= L; down = tm.face_normals[f1] + tm.face_normals[f2]; down -= (down @ e) * e; down /= np.linalg.norm(down)
        for sgn in (1, -1):
            R1 = frame_rot(down, sgn * e, np.array([0, 0, -1.0]), sd)   # 손 좌표 → 세계: 날 이등분선이 아래로
            for phi in np.radians(np.arange(-45, 46, 5)):              # 날 축 둘레로 더 기울여 손이 날보다 높이 있게
                Rh = frame_rot(sd, np.cross(sd, [0, 0, 1.0]) / np.linalg.norm(np.cross(sd, [0, 0, 1.0])), sd, np.cross(sd, [0, 0, 1.0]) / np.linalg.norm(np.cross(sd, [0, 0, 1.0])))
                c_, s_ = np.cos(phi), np.sin(phi); K = np.array([[0, -sd[2], sd[1]], [sd[2], 0, -sd[0]], [-sd[1], sd[0], 0]])
                Rh = (np.eye(3) + s_ * K + (1 - c_) * K @ K) @ R1
                Vw = Vh @ Rh.T; Cw = corners @ Rh.T; clear = Cw[:, 2].min() - Vw[:, 2].min()
                if clear < CLEAR: continue
                A, ed, Ls, W = tool_contact(Vw, E, np.array([0, 0, -1.0]))
                if A <= 0 or Ls < span * 0.8 or W > 2.5e-4 + 2 * np.tan(np.pi / 2 - ang / 2) * 5e-4: continue   # 기울여도 날이 무뎌지지 않게
                score = (ang, clear)
                if best is None or score > best[0]: best = (score, A, mat_quat(Rh))
    return None if best is None else best[1:]


def saw(sc, rec, tool, strokes=90, amp=0.012, period=0.5, press=0.015, cut_z=0.10, h=1, force=None, executor=True):
    """L2 누르며 움직이기: 쥔 조각의 날(rec['edge'])이 +x(막대 쪽)를 보게 손을 z축 둘레로 돌린 뒤, 날 가운데를 세운 막대의 −x 면에
    대고 강성 3,000 N/m × press의 힘으로 y를 따라 왕복한다(B 실행기). 막대가 둘로 나뉘면 멈춘다."""
    w, p = sc['world'], sc['puppet']
    def edge_now():
        V, _ = w.mesh_world(tool); a, b = V[rec['edge'][0]], V[rec['edge'][1]]; mid = (a + b) / 2
        u = mid - V.mean(0); u[2] = 0; return mid, u / np.linalg.norm(u)
    x, q, _ = p.hand_pose(h)
    yield from p.goto(h, x + [0, 0, 0.12], q=q, T=0.5)
    mid, u = edge_now(); x, q, _ = p.hand_pose(h)
    qz = axis_angle([0, 0, 1], -np.arctan2(u[1], u[0])); q1 = qmul(qz, q)       # 날 쪽(u)을 +x로
    yield from p.goto(h, x, q=q1, T=0.8)
    mid, u = edge_now(); x, q, _ = p.hand_pose(h); off = mid - x
    Vs, _ = w.mesh_world(sc['stick']); face = np.array([Vs[:, 0].min(), STICK_AT[1], TOP + cut_z])
    rec['edge_area'] = tool_contact(w.mesh_world(tool)[0], edges(w.geom.get(tool)['F']), np.array([1.0, 0, 0]))[0]
    yield from p.goto(h, face - [0.10, 0, 0] - off, q=q1, T=0.8)          # 막대 앞 10 cm에서 수평으로 다가간다
    yield from p.goto(h, face - [0.02, 0, 0] - off, q=q1, T=0.6)
    n0 = len(wood_pieces(w)); rec['cut_s'] = None; i = 0
    if not executor:                                                       # C 대용의 L1 톱질: 날을 틱마다 보며 맞춘다(BM3에서 실행기로 아직 통과하지 못한 실험, ARCHITECTURE 15.12절)
        for i in range(int(round(strokes * period / 0.01))):
            ph = 2 * np.pi * i * 0.01 / period
            mid, _ = edge_now(); x, _, _ = p.hand_pose(h); off = 0.8 * off + 0.2 * (mid - x)
            p.set_hand(h, face + [press * min(1.0, i / 50), amp * np.sin(ph), 0] - off, [0, amp * 2 * np.pi / period * np.cos(ph), 0], q1)
            yield
            if len(wood_pieces(w)) > n0: rec['cut_s'] = (i + 1) * 0.01; return
        return
    # B 실행기(BM3): 날 가운데(손 기준 어림)를 막대 −x 면에 대고 +x로 K × press 힘으로 누르며 y로 왕복한다. 실행기는 눈이 없다(자기 몸 감각만):
    # C 대용이 BURST번마다 날을 보고 다시 겨냥한다(정답 되먹임을 틱마다 하던 것 대신. 끊지 않으면 날이 y로 흘러 막대를 벗어났다)
    from ..b_body import l2 as L2
    BURST = 16
    for _b in range(-(-strokes // BURST)):
        mid, _ = edge_now()
        if p.held(h) is None or np.linalg.norm(p.in_hand(mid, h)) > 0.6: return   # 쥔 것을 놓쳤거나 조각이 깨져 날 점이 엉뚱해졌다(C 대용이 본다. 자루에 묶인 날은 손에서 멀다)
        args = [*p.to_body(face), *p.dir_body([0, amp, 0]), force or L2.K * press, period, min(BURST, strokes - _b * BURST), *p.in_hand(mid, h), *p.dir_body([1.0, 0, 0]), 0]
        for _ in p.l2(L2.PRESS, args, h):
            yield; i += 1
            if len(wood_pieces(w)) > n0: rec['cut_s'] = i * 0.01; return


def wood_pieces(w):
    return [o for o, v in w.objects.items() if v['material'] == 'wood' and v['body'] is not None and not v.get('static')]


def script(sc, rec):
    """EXP01 전체: 떼기 → 망치돌 내려놓기 → 조각 앞으로 걸어가 쥐기 → 막대 앞으로 돌아와 자르기."""
    w, p = sc['world'], sc['puppet']
    yield from knap_until_flake(sc, rec)
    if rec['flake'] is None: return
    yield from put_down(sc, 1, (0.12, -0.50))                # 망치돌은 작업대 밖 땅에
    yield from p.wait(1.5)                                  # 조각이 멈출 때까지
    V, _ = w.mesh_world(rec['flake']); spot, rec['reach_depth'] = stand_for(V.mean(0)[:2])
    yield from route(p, spot)
    rec['edge'] = choose_edge(w, rec['flake'])
    yield from pick(sc, rec, rec['flake'], edge=rec['edge'])
    if not rec['picked']: return
    x, q, _ = p.hand_pose(1); yield from p.goto(1, x + [0, 0, 0.12], q=q, T=0.5)
    yield from route(p, (BENCH[0] - 0.22, STICK_AT[1] + 0.22, 0.0))
    yield from saw(sc, rec, rec['flake'])
