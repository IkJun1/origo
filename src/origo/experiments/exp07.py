"""EXP07 수렵(REQUIREMENTS 4절, G03 K03 S04): 던지거나 친 물체가 동물을 다치게 한다. 사체를 부위로 자른다.
개체 하나가 낮은 벽으로 둘린 바위 단(높이 0.85 m, 0.6 × 0.7 m) 앞에 선다. 단 위에 산토끼만 한 동물(약 2.3 kg, 돌아다니고 풀 뜯고 달아난다)과
던질 돌(약 0.7 kg) 여덟. 왼손에 부싯돌 칼(쐐기).
스크립트 제어기(B 명령만): 돌을 집어 동물에게 던진다(L2 던지기, 빗나가면 떨어진 자리를 보고 겨냥을 고친다) → 죽을 때까지 되풀이 →
단을 돌아 사체 옆으로 가서 칼로 사체를 그어(L2 누르며 움직이기) 둘로 자른다.
부상·죽음은 충돌 에너지·도구 형상·물성(g_ecology/animals.py), 자르기는 S04(cutting)가 정한다.
장면 단순화: 개체가 쪼그리지 못해(손이 0.7 m 밑에 닿지 않는다) 동물이 작업 높이의 바위 단에 산다."""
import numpy as np
from ..w_world.world import World
from ..i_interface.puppet import Puppet
from ..i_interface import body_spec as bs
from .common import throw, lowest_point, launch_dir
from .exp01 import step, TOP, HOME, pick
from .exp10 import stroke

TER = (0.25, 0.85, -0.35, 0.35)        # x0 x1 y0 y1(어느 자리도 가장자리에서 30 cm 안: 손이 닿는다)
HARE_AT = np.array([0.62, 0.12]); STONES = [np.array([x, y]) for x in (0.32, 0.41) for y in (-0.29, -0.21, -0.13, -0.05)]


def build(seed=0, threads=4):
    w = World(seed=seed, threads=threads, air=dict(half=8.0, height=6.0)); k = w.add_agent(*HOME)
    x0, x1, y0, y1 = TER
    w.add_object('granite', 'box', [(x1 - x0) / 2, (y1 - y0) / 2, TOP / 2], [(x0 + x1) / 2, (y0 + y1) / 2, TOP / 2], static=True)
    for cx, cy, hx, hy in (((x0 + x1) / 2, y0 + 0.006, (x1 - x0) / 2, 0.006), ((x0 + x1) / 2, y1 - 0.006, (x1 - x0) / 2, 0.006),
                           (x0 + 0.006, (y0 + y1) / 2, 0.006, (y1 - y0) / 2), (x1 - 0.006, (y0 + y1) / 2, 0.006, (y1 - y0) / 2)):
        w.add_object('granite', 'box', [hx, hy, 0.05], [cx, cy, TOP + 0.05], static=True)        # 낮은 벽(10 cm)
    hare = w.animals.add('hare', [*HARE_AT, TOP])
    stones = [w.add_object('granite', 'box', [0.035, 0.035, 0.027], [*xy, TOP + 0.028]) for xy in STONES]        # 약 0.7 kg
    p = Puppet(w, k); x, q, _ = p.hand_pose(0); H = 0.04
    P = np.array([[xx, yy, z] for yy in (-0.03, 0.03) for xx, z in ((0.0, 0.0), (-0.004, H), (0.004, H))])     # 날이 아래인 칼(쐐기각 약 11°)
    knife = w.add_object('flint', 'hull', P, x + [0, 0, -bs.HAND['half'][2] - 0.002 - H], sleep_allowed=False)
    w.core.grip(k, 0)
    sc = dict(world=w, puppet=p, k=k, hare=hare, stones=stones, knife=knife)
    step(sc, p.wait(0.8))
    return sc


def hare_pos(w, hare):
    return w.core.poses64(np.array([w.objects[hare]['body']], np.uint32))[0, :3]


def hunt(sc, rec, tries=8, speed=8.0):
    """돌을 하나씩 집어 8 m/s로 던진다(A166 전에는 6 m/s: 놓는 속도가 정확해져 돌이 덜 굴러 한 번에 덜 다쳤다). 떨어진 자리(높이 TOP + 4 cm를 지날 때)와 노린 자리의 차를 다음 겨냥에서 뺀다."""
    w, p = sc['world'], sc['puppet']; aim = np.zeros(2); rec['throws'] = []
    for st in sc['stones'][:tries]:
        if not w.animals.a[sc['hare']]['alive']: break
        yield from pick(sc, rec, st, h=1)
        if not rec['picked']: continue
        x, q, _ = p.hand_pose(1); yield from p.goto(1, [0.2, x[1], TOP + 0.35], q=q, T=0.6)
        hp = hare_pos(w, sc['hare']); tgt = np.array([hp[0] + aim[0], hp[1] + aim[1], TOP + 0.05])
        sb = w.objects[st]['body']; X = w.core.poses64(np.array([sb], np.uint32))[0, :3]
        R = np.array([0.38, X[1], TOP + 0.30]); land = []                    # 놓는 점: 어깨 앞(휘두르기 시작이 손에 닿는 곳)
        def watch():
            Y = w.core.poses64(np.array([sb], np.uint32))[0]
            if not land and p.held(1) is None and Y[2] < TOP + 0.04 + 0.025 and Y[9] < 0: land.append(Y[:2].copy())   # 놓은 뒤에만
        for _ in throw(p, 1, X, R, tgt, speed=speed, run=0.25):
            yield; watch()
        for _ in range(100):
            yield; watch()
            if land: break
        hp = hare_pos(w, sc['hare'])
        if land: aim = np.clip(aim - 0.8 * (land[0] - tgt[:2]), -0.3, 0.3)   # 다음은 빗나간 만큼 반대로 겨눈다(±30 cm까지)
        rec['throws'].append(dict(target=tgt[:2].tolist(), land=land[0].tolist() if land else None, alive=w.animals.a[sc['hare']]['alive'],
                                  damage=w.animals.a[sc['hare']]['damage']))
    rec['dead'] = not w.animals.a[sc['hare']]['alive']


def butcher(sc, rec):
    """단을 돌아 사체에서 가장 가까운 가장자리 밖에 사체를 마주 보고 선다 → 오른손으로 사체를 붙잡고 칼(왼손)로 윗면을 가로질러 긋는다(B 실행기). 둘로 나뉘면 rec['parts'].
    붙잡지 않으면 칼질에 사체가 끌려가 홈이 이어지지 않았다(BM3)."""
    w, p = sc['world'], sc['puppet']; c = hare_pos(w, sc['hare']); x0, x1, y0, y1 = TER
    sides = [(c[0] - x0, np.array([1.0, 0]), np.array([x0, c[1]])), (x1 - c[0], np.array([-1.0, 0]), np.array([x1, c[1]])),
             (c[1] - y0, np.array([0, 1.0]), np.array([c[0], y0])), (y1 - c[1], np.array([0, -1.0]), np.array([c[0], y1]))]
    _, face, foot = min(sides, key=lambda t: t[0]); left = np.array([-face[1], face[0]])
    spot = foot - face * 0.22                                               # 가장자리 밖 22 cm, 사체를 마주 본다(두 손이 다 닿게)
    corners = [np.array([x0 - 0.45, y0 - 0.45]), np.array([x1 + 0.45, y0 - 0.45]), np.array([x1 + 0.45, y1 + 0.45]), np.array([x0 - 0.45, y1 + 0.45])]
    here = p.torso()[0][:2]; path = [here]
    for _ in range(3):                                                    # 단 밖 모서리를 따라 돈다(곧장 가면 단에 막힐 때)
        far = spot - face * 0.25
        if _clear(path[-1], far, TER): break
        nxt = min(corners, key=lambda k: np.linalg.norm(k - path[-1]) + np.linalg.norm(far - k) if _clear(path[-1], k, TER) and not any(np.allclose(k, v) for v in path) else 1e9); path.append(nxt)   # 지난 모서리는 다시 고르지 않는다
    yaw = float(np.arctan2(face[1], face[0]))
    for q_ in path[1:]: yield from p.walk_to(q_[0], q_[1], yaw)
    yield from p.walk_to(*(spot - face * 0.25), yaw); yield from p.walk_to(*spot, yaw)
    n0 = sum(v['material'] == 'flesh' and v['body'] is not None for v in w.objects.values())
    V, _ = w.mesh_world(sc['hare']); c = (V.min(0) + V.max(0)) / 2; top = np.array([c[0], 0, V[:, 2].max()])   # 테두리 상자 가운데(꼭짓점 평균은 한쪽으로 몰린다)
    from ..o_optics.scene import quat_mat
    ct, qt_ = p.torso(); sh = ct + quat_mat(np.asarray(qt_)[None])[0] @ [0, -bs.SHOULDER['y'], bs.SHOULDER['z'] - bs.TORSO['z']]   # 오른쪽 어깨
    u = (sh - c)[:2]; u /= np.linalg.norm(u); hxy = c[:2] + u * 0.08              # 사체 가운데에서 오른쪽 어깨 쪽으로 8 cm(돌아간 상자의 테두리 상자 귀퉁이는 사체 밖일 수 있다)
    if abs(hxy[0] - c[0]) < 0.06: hxy[0] = c[0] + np.copysign(0.06, hxy[0] - c[0])   # 자르는 선(x = c)과 6 cm 넘게
    hold = np.array([*hxy, V[:, 2].max()])
    rec['hold_dist'] = float(np.linalg.norm(hold + [0, 0, bs.HAND['half'][2]] - sh))   # 손 중심이 갈 자리(손바닥이 윗면에)까지
    if rec['hold_dist'] < 0.6:
        qd = np.asarray(qt_, float); top_h = hold + [0, 0, bs.HAND['half'][2] + 0.06]
        yield from p.goto(1, top_h, q=qd, T=0.8)
        for i in range(1, 121):                                            # 내려가며 쥐기를 시도한다(exp01.pick과 같은 꼴)
            p.set_hand(1, top_h - [0, 0, 0.075 * i / 120], [0, 0, -0.0625], qd); p.grip(1); yield
            if p.held(1) == w.objects[sc['hare']]['body']: break
            if p.held(1) is not None: p.release(1)
        p.hold(1)
    rec['hare_held'] = p.held(1) == w.objects[sc['hare']]['body']
    if rec['hare_held']:                                                   # 벽에 붙은 사체는 칼이 끝까지 못 지난다: 쥔 채 단 가운데 쪽으로 끌어 온다(10 cm까지)
        mid = np.array([(x0 + x1) / 2, (y0 + y1) / 2]); dxy = mid - c[:2]; dxy *= min(1.0, 0.10 / max(np.linalg.norm(dxy), 1e-9))
        x, q, _ = p.hand_pose(1); yield from p.goto(1, x + [*dxy, 0.0], q=q, T=0.8); p.hold(1); yield from p.wait(0.3)
        V, _ = w.mesh_world(sc['hare']); c = (V.min(0) + V.max(0)) / 2; top = np.array([c[0], 0, V[:, 2].max()])
    for k in range(4):
        yield from stroke(sc, rec, 0, sc['knife'], top, c[1] - 0.07, c[1] + 0.07, press=0.025, speed=0.05, passes=4, key='knife')
        if sum(v['material'] == 'flesh' and v['body'] is not None for v in w.objects.values()) > n0: break
    if rec['hare_held']: p.release(1)
    rec['parts'] = sum(v['material'] == 'flesh' and v['body'] is not None for v in w.objects.values())


def _clear(a, b, ter, m=0.30):
    """선분 a→b가 단(여유 m)을 지나지 않는가."""
    x0, x1, y0, y1 = ter[0] - m, ter[1] + m, ter[2] - m, ter[3] + m
    for t in np.linspace(0, 1, 40):
        q_ = a + (b - a) * t
        if x0 < q_[0] < x1 and y0 < q_[1] < y1: return False
    return True


def script(sc, rec):
    yield from hunt(sc, rec)
    if rec['dead']: yield from butcher(sc, rec)
