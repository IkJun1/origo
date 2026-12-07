"""EXP02 목재(REQUIREMENTS 4절, M01 S01 S03 S04): 나무를 자르고 쪼갠다. 결 방향이 결과를 바꾼다.
개체 하나가 작업대 앞에 선다. 오른손에 부싯돌 손도끼(쐐기, 날은 손 y 방향, 아래). 작업대 위에 돌 소켓에 세운 통나무(6 × 6 × 12 cm, 결 = 세로),
눕힌 통나무(결 = x), 두 받침돌에 걸친 막대(40 cm × 1 cm, 휘는 막대 S01).
스크립트 제어기(B 명령만): 세운 통나무 끝(결 끝)을 손도끼로 갈라질 때까지 내리친다 → 같은 손도끼로 눕힌 통나무 옆을 같은 횟수
날이 결을 가로지르게 친다(갈라지지 않는다) → 왼손 손바닥으로 막대 가운데를 눌러 부러뜨린다.
갈라짐·부러짐은 결 방향 파괴 에너지·휨 강도(물성)와 충돌·형상에서 나온다(fracture.wedge, World.add_stick)."""
import numpy as np
from ..w_world.world import World
from ..i_interface.puppet import Puppet, qmul, axis_angle
from ..i_interface import body_spec as bs
from .common import prism, strike
from .exp01 import step, TOP, BENCH, HOME

LOG_AT = np.array([0.40, -0.24]); LYING_AT = np.array([0.40, -0.10]); STICK_Y = 0.07; STICK_X = (0.24, 0.60)   # 눕힌 통나무는 막대에서 14 cm(BM3: 실행 잡음으로 비껴 맞은 통나무가 8 cm 옆 막대를 쳐 떨어뜨렸다)


def axe_pts(L=0.07, H=0.09, T=0.035):
    """쐐기 손도끼(날은 y 방향, z = 0), 등 두께 T. 약 0.29 kg(부싯돌)."""
    return np.array([[x, y, z] for y in (-L / 2, L / 2) for x, z in ((0.0, 0.0), (-T / 2, H), (T / 2, H))])


def build(seed=0, threads=4):
    w = World(seed=seed, threads=threads, air=dict(half=8.0, height=6.0)); k = w.add_agent(*HOME)
    x0, x1, y0, y1 = BENCH
    w.add_object('granite', 'box', [(x1 - x0) / 2, (y1 - y0) / 2, TOP / 2], [(x0 + x1) / 2, (y0 + y1) / 2, TOP / 2], static=True)
    for cx, cy, hx, hy in ((LOG_AT[0] - 0.0405, LOG_AT[1], 0.01, 0.05), (LOG_AT[0] + 0.0405, LOG_AT[1], 0.01, 0.05),
                           (LOG_AT[0], LOG_AT[1] - 0.0405, 0.0305, 0.01), (LOG_AT[0], LOG_AT[1] + 0.0405, 0.0305, 0.01)):
        w.add_object('granite', 'box', [hx, hy, 0.03], [cx, cy, TOP + 0.03], static=True)            # 돌 소켓(깊이 6 cm)
    log = w.add_object('wood', 'hull', prism((0.06, 0.06), (0.06, 0.06), 0.12), [*LOG_AT, TOP + 0.0005])                # 결 = z(가장 긴 축). 12 cm: 손도끼를 휘두를 높이가 닿는다
    lying = w.add_object('wood', 'hull', prism((0.2, 0.06), (0.2, 0.06), 0.06), [*LYING_AT, TOP + 0.0005])             # 결 = x
    for x in STICK_X: w.add_object('granite', 'box', [0.015, 0.03, 0.02], [x, STICK_Y, TOP + 0.02], static=True)   # 받침돌(평평한 윗면: 눌러도 막대가 미끄러져 내리지 않게)
    sid = w.add_stick('wood', 0.44, 0.01, 4, [(STICK_X[0] + STICK_X[1]) / 2, STICK_Y, TOP + 0.04 + 0.0055])
    p = Puppet(w, k); x, q, _ = p.hand_pose(1); H = 0.09
    axe = w.add_object('flint', 'hull', axe_pts(H=H), x + [0, 0, -bs.HAND['half'][2] - 0.002 - H], sleep_allowed=False)
    w.core.grip(k, 1)
    sc = dict(world=w, puppet=p, k=k, log=log, lying=lying, stick=sid, axe=axe)
    step(sc, p.wait(0.8))
    return sc


def wood_pieces(w):
    return [o for o, v in w.objects.items() if v['material'] == 'wood' and v['body'] is not None and not v.get('static')]


def blade(w, axe):
    """날 가운데와 날 방향: 날 쪽 꼭짓점(가장 낮은 점에서 2 cm 안)의 평균과 그 점들이 가장 길게 퍼진 가로 방향(날이 이 빠져 납작해져도. 가장 낮은 점은 날 한쪽 끝이다)."""
    V, _ = w.mesh_world(axe); B = V[V[:, 2] < V[:, 2].min() + 0.02]; m = B.mean(0)
    return m, np.linalg.svd((B - m)[:, :2], full_matrices=False)[2][0]


def square_blade(sc, h=1):
    """C 대용이 날을 보고 손목을 세로축으로 돌려 날을 세계 y에 맞춘다(타격에 도끼가 손에서 돌거나 손이 비틀려도. 가로결이 결 따라 갈라진 원인, A129)."""
    w, p = sc['world'], sc['puppet']; e = blade(w, sc['axe'])[1]
    a = np.arctan2(e[1], e[0]) % np.pi - np.pi / 2                                       # y에서 벗어난 각(날은 앞뒤가 같다)
    if abs(a) < np.radians(5): return
    x, q, _ = p.hand_pose(h)
    yield from p.goto(h, x, q=qmul(axis_angle((0, 0, 1), -a), q), T=0.4)


def chop(sc, rec, target, key, n=12, speed=4.0):
    """손도끼 날 가운데로 target 물체 윗면 가운데를 위에서 친다. 갈라지면 멈춘다. rec[key] = (친 횟수, 갈라졌나).
    4 m/s(A129): 6 m/s 명령은 팔이 따르지 못해 날이 떨어지는 자리가 ±3 cm 흩어지고 겨냥 높이에 못 미치기도 해 모서리·돌 소켓을 쳤다(부싯돌 날이 이 빠짐)."""
    w, p = sc['world'], sc['puppet']
    for i in range(n):
        V, _ = w.mesh_world(target); tgt = np.array([V[:, 0].mean(), V[:, 1].mean(), V[:, 2].max()])
        n0 = len(wood_pieces(w))
        yield from square_blade(sc)
        yield from strike(p, 1, blade(w, sc['axe'])[0], tgt, d=(0, 0, -1), speed=speed)
        yield from p.wait(0.3)
        rec[key + '_held'] = p.held(1) == w.objects[sc['axe']]['body']
        if len(wood_pieces(w)) > n0: rec[key] = (i + 1, True); return
        if not rec[key + '_held']: break
    rec[key] = (i + 1, False)


def press_stick(sc, rec, depth=0.08, h=0):
    """왼손 손바닥을 막대 가운데 위에서 내려 손 목표를 depth만큼 아래에 둔다(미는 힘 ≈ 강성 × depth, 상한 300 N)."""
    w, p = sc['world'], sc['puppet']
    objs = w.sticks[sc['stick']]['objs']; Vs = np.concatenate([w.mesh_world(o)[0] for o in objs])
    mid = np.array([(STICK_X[0] + STICK_X[1]) / 2, STICK_Y, Vs[:, 2].max()]); q = np.asarray(p.torso()[1], float)
    top = mid + [0, 0, bs.HAND['half'][2] + 0.05]; x, _, _ = p.hand_pose(h)
    yield from p.goto(h, [x[0], x[1], top[2] + 0.1], q=q, T=0.6)          # 먼저 들어 올려 막대를 쓸지 않게
    yield from p.goto(h, top + [0, 0, 0.1], q=q, T=0.8)
    yield from p.goto(h, top, q=q, T=0.5)
    from ..b_body import l2 as L2                                          # 누르기는 B 실행기(BM3): 손바닥 가운데를 막대 윗면에 대고 K × (5 cm + depth) 힘(구동기 상한 300 N)
    palm = [0.0, 0.0, -bs.HAND['half'][2]]
    for _ in p.l2(L2.PRESS, [*p.to_body(mid), 0, 0, 0, min(bs.DRIVE['Fmax'], L2.K * (0.05 + depth)), 1.5, 1, *palm], h):
        yield
        if len(w.stick_parts(sc['stick'])) > 1: break
    rec['stick_parts'] = len(w.stick_parts(sc['stick']))
    x, _, _ = p.hand_pose(h); yield from p.goto(h, x + [0, 0, 0.12], q=q, T=0.5)


def script(sc, rec):
    """EXP02 전체: 결 끝 쪼개기 → 결 가로 타격(대조) → 막대 부러뜨리기."""
    w, p = sc['world'], sc['puppet']
    yield from chop(sc, rec, sc['log'], 'end_grain', n=20)
    yield from chop(sc, rec, sc['lying'], 'cross_grain', n=max(rec['end_grain'][0], 10))
    x, q, _ = p.hand_pose(1); yield from p.goto(1, [x[0], x[1], x[2] + 0.15], q=q, T=0.5)   # 손도끼를 들어 옆(오른쪽)으로 비킨다
    yield from p.goto(1, [0.25, -0.35, x[2] + 0.15], q=q, T=0.8)
    yield from press_stick(sc, rec)
