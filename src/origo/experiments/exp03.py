"""EXP03 불(REQUIREMENTS 4절): 마찰 열로 불을 붙이고, 불이 번지고 꺼진다. 숯과 재가 남는다. 젖은 연료는 붙지 않는다.
개체 하나가 돌 작업대 앞에 선다. 작업대 위에 마른 나무판(불판, −x 끝 턱이 막는다), 비빌 막대, 불판 끝에 가는 불쏘시개, 그 위에 잔가지와 장작.
스크립트 제어기(B 명령만): 막대 한쪽 끝을 쥐고 기울여 다른 끝을 불판에 대고 비빈다(L2 누르며 움직이기, 불 쟁기). 막대 끝에 불이 붙으면
그 끝을 불쏘시개에 댄다. 발화·확산·꺼짐·숯·재는 열·불 모듈이 물성과 형상에서 계산한다."""
import numpy as np
from ..w_world.world import World
from ..i_interface.puppet import Puppet, axis_angle, qmul
from ..i_interface import body_spec as bs
from .common import prism
from .exp01 import step

TOP = 0.85
BENCH = (0.22, 0.72, -0.45, 0.15)
HOME = (0.0, -0.05, 0.0)
HEARTH_AT = np.array([0.40, -0.25])


def build(seed=0, threads=4, wet=False, moisture=0.6):
    """wet: 막대·불판·불쏘시개·잔가지·장작이 모두 젖었다(물 = 마른 질량 × moisture)."""
    w = World(seed=seed, threads=threads, air=dict(half=16.0, height=8.0)); k = w.add_agent(*HOME)
    x0, x1, y0, y1 = BENCH
    w.add_object('granite', 'box', [(x1 - x0) / 2, (y1 - y0) / 2, TOP / 2], [(x0 + x1) / 2, (y0 + y1) / 2, TOP / 2], static=True)
    def wood(P, pos, q=(1, 0, 0, 0)):
        o = w.add_object('wood', 'hull', P, pos, q=q)
        if wet: w.ledger.open(('water', o), 0.0); w.ledger.transfer(('external', 'world'), ('water', o), moisture * w.ledger[('object', o)])
        return o
    hearth = wood(prism((0.28, 0.08), (0.28, 0.08), 0.04), [*HEARTH_AT, TOP + 0.0005])
    w.add_object('granite', 'box', [0.01, 0.05, 0.02], [HEARTH_AT[0] - 0.15, HEARTH_AT[1], TOP + 0.02], static=True)   # 불판 −x 끝 턱(비빌 때 밀리지 않게)
    stick = wood(prism((0.26, 0.012), (0.26, 0.012), 0.012), [0.45, -0.06, TOP + 0.0005])
    # 모닥불 쌓기: 불판 +x 끝 위에 가는 불쏘시개(3 mm × 8 cm, y 방향, 4 × 4단), 그 위에 잔가지(연필 굵기 6 mm × 15 cm, x 방향),
    # 그 위에 장작(3 cm × 20 cm, y 방향). 잔가지 끝은 받침돌이 받친다
    rng = np.random.default_rng(seed + 5); tinder = []; z = TOP + 0.0405; x0 = 0.50
    for i in range(16):
        tinder.append(wood(prism((0.003, 0.08), (0.003, 0.08), 0.003), [x0 + 0.0045 * (i % 4) + rng.uniform(-5e-4, 5e-4), HEARTH_AT[1], z + 0.0032 * (i // 4)]))
    z += 0.0032 * 4
    zk = z
    kindling = [wood(prism((0.15, 0.006), (0.15, 0.006), 0.006), [x0 + 0.06, HEARTH_AT[1] - 0.02 + 0.008 * (i % 6), z + 0.0005 + 0.0065 * (i // 6)]) for i in range(16)]
    w.add_object('granite', 'box', [0.03, 0.05, (zk + 0.0005 - TOP) / 2], [x0 + 0.12, HEARTH_AT[1], TOP + (zk + 0.0005 - TOP) / 2], static=True)   # 잔가지 끝 받침돌
    log = wood(prism((0.02, 0.15), (0.02, 0.15), 0.02), [x0 + 0.05, HEARTH_AT[1], zk + 0.0200])
    p = Puppet(w, k)
    sc = dict(world=w, puppet=p, k=k, hearth=hearth, stick=stick, tinder=tinder, kindling=kindling, log=log, fuel=[hearth, stick, *tinder, *kindling, log])
    step(sc, p.wait(0.5))
    return sc


def burning(w, o):
    b = w.fire.burn.get(o); return b is not None and (b.flaming or b.glowing) and w.objects[o]['body'] is not None


def tip(w, o):
    """막대의 가장 낮은 끝(꼭짓점 1 mm 안 평균)."""
    V, _ = w.mesh_world(o); return V[V[:, 2] < V[:, 2].min() + 1e-3].mean(0)


def grip_end(sc, rec, overlap=0.06, h=1):
    """막대의 몸 쪽(−x) 끝 overlap만 손바닥으로 덮어 쥔다: 나머지가 손 앞으로 나온다.
    overlap 0.06(A123): 0.03이면 끝을 50 N으로 누를 때 손바닥 기준 꺾는 토크가 15.9 N·m로 쥐기 상한(15)을 넘어 3.5초에 놓쳤다
    (예전 판정은 손 중심 기준이라 13.2로 덜 셌다). 손을 3 cm 더 앞으로 쥔다."""
    w, p = sc['world'], sc['puppet']
    V, _ = w.mesh_world(sc['stick']); end = V[:, 0].min(); top = V[:, 2].max(); y = V[:, 1].mean()
    hx = bs.HAND['half'][0]; xy = np.array([end + overlap - hx, y]); qd = np.asarray(p.torso()[1], float)
    yield from p.goto(h, [xy[0], xy[1], top + bs.HAND['half'][2] + 0.06], q=qd, T=0.8)
    x0 = np.array([xy[0], xy[1], top + bs.HAND['half'][2] + 0.06]); n = 120
    for i in range(1, n + 1):
        p.set_hand(h, x0 - [0, 0, 0.075 * i / n], [0, 0, -0.075 / (n * 0.01)], qd); p.grip(h); yield
        if p.held(h) == w.objects[sc['stick']]['body']: break
        if p.held(h) is not None: p.release(h)
    p.hold(h); yield from p.wait(0.1)
    rec['gripped'] = p.held(h) == w.objects[sc['stick']]['body']


def plough(sc, rec, seconds=60.0, force=50.0, amp=0.04, period=0.8, pitch=0.6, h=1):
    """불 쟁기(L2 누르며 움직이기, B 실행기): 손을 y축 둘레로 pitch만큼 숙여 막대 끝을 불판 윗면 가운데에 대고, force N으로 누르며 x를 따라 왕복한다.
    막대 끝에 불이 붙으면(rec['ember_s']) 멈춘다. force 50 N: 옛 스크립트의 평균 법선 힘(29 N)인 30 N으로는 불씨까지 45초가 걸려 그동안 막대가 불쏘시개
    더미를 8~12 cm 밀었다. 50 N이면 10초이고 더미가 2 cm만 밀린다(쥐기 토크 상한 안, BM3)."""
    w, p = sc['world'], sc['puppet']
    x, q, _ = p.hand_pose(h)
    yield from p.goto(h, x + [0, 0, 0.12], q=q, T=0.6)
    x, q, _ = p.hand_pose(h); q1 = qmul(axis_angle([0, 1, 0], pitch), q)
    yield from p.goto(h, x, q=q1, T=0.8)
    Vh, _ = w.mesh_world(sc['hearth']); target = np.array([HEARTH_AT[0], HEARTH_AT[1], Vh[:, 2].max()])
    x, _, _ = p.hand_pose(h); off = tip(w, sc['stick']) - x
    yield from p.goto(h, target + [0, 0, 0.03] - off, q=q1, T=0.8)
    rec['ember_s'] = None; i = 0
    # 비비기는 B 누르며 움직이기 실행기(BM3): 막대 끝(손 기준 어림)을 불판 가운데에 대고 힘 force로 x를 따라 왕복한다
    from ..b_body import l2 as L2
    args = [*p.to_body(target), *p.dir_body([amp, 0, 0]), force, period, int(round(seconds / period)), *p.in_hand(tip(w, sc['stick']), h)]
    for _ in p.l2(L2.PRESS, args, h):
        yield; i += 1
        if burning(w, sc['stick']): rec['ember_s'] = i * 0.01; return


def light_tinder(sc, rec, hold_s=60.0, h=1):
    """막대 끝(불씨)을 불쏘시개 더미에 대고 기다린다. 불쏘시개 하나라도 붙으면 rec['tinder_s']."""
    w, p = sc['world'], sc['puppet']
    x, q, _ = p.hand_pose(h)
    yield from p.goto(h, x + [0, 0, 0.05], q=q, T=0.4)
    Vt = np.concatenate([w.mesh_world(o)[0] for o in sc['tinder'] if w.objects[o]['body'] is not None])
    goal = np.array([Vt[:, 0].mean(), Vt[:, 1].mean(), Vt[:, 2].max() + 0.003])
    x, _, _ = p.hand_pose(h); off = tip(w, sc['stick']) - x
    yield from p.goto(h, goal - off, q=q, T=0.8)
    rec['tinder_s'] = None
    for i in range(int(hold_s / 0.01)):
        yield
        if any(burning(w, o) for o in sc['tinder']): rec['tinder_s'] = (i + 1) * 0.01; break
    yield from p.wait(3.0)                                   # 불이 자리 잡을 때까지 더 댄다
    x, _, _ = p.hand_pose(h)
    yield from p.goto(h, x + [-0.05, 0, 0.10], q=q, T=0.6)
    p.release(h); yield from p.wait(0.5)                     # 타는 막대는 불 위에 떨어뜨린다


def script(sc, rec, burn_s=900.0, rub_s=60.0):
    """EXP03 전체: 쥐기 → 비비기(불씨) → 불쏘시개에 대기 → 번지고 꺼질 때까지 기다린다(burn_s)."""
    w, p = sc['world'], sc['puppet']
    yield from grip_end(sc, rec)
    if not rec['gripped']: return
    yield from plough(sc, rec, seconds=rub_s)
    if rec['ember_s'] is None: return
    yield from light_tinder(sc, rec)
    t = 0.0; rec['ignited'] = set(); rec['all_out_s'] = None
    while t < burn_s:
        yield; t += 0.01
        rec['ignited'] |= {o for o in sc['fuel'] if o in w.fire.burn and (w.fire.burn[o].flaming or w.fire.burn[o].glowing or w.fire.burn[o].char > 0 or w.objects[o]['body'] is None)}
        if t > 5 and int(t * 100) % 100 == 0 and not any(burning(w, o) for o in sc['fuel']): rec['all_out_s'] = t; return
