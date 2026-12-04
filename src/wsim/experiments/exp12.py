"""EXP12 자루 붙이기(REQUIREMENTS 4절, D11, S06 T01 S04 K04): 불에 데운 송진 판을 자루 끝에 얹고 돌날을 눌러 붙인다.
식으면 날을 단 자루로 널을 자르고, 과하중이면 날이 떨어진다.
작업대(EXP11 배치를 넓힘) 위에 나무 자루·부싯돌 날(EXP11과 같은 쐐기)·소켓에 세운 널·멈춤 돌, 뒤쪽에 화덕(받침돌 두 줄, 그 위에 걸친 돌판, 판 위에 송진).
스크립트 제어기(B 명령만): 장작에 불이 붙어 송진이 무르면(판 열량 평균 85 °C) 송진을 쥐어 자루 +x 끝 위에 놓고 → 날을 쥐어 송진 위에 놓고 눌렀다 놓는다
→ 송진이 식어 굳으면(이음) 자루를 쥐어 날로 널을 자르고 → 도구를 작업대에 눕혀 자루 끝을 손바닥으로 받쳐 날 끝을 멈춤 돌에 밀어 이음 상한을 넘긴다(떨어진다).
불붙이기는 EXP05와 같이 장작 하나에 불꽃 열흐름을 준다. 무름·굳음·이음 세기는 열 모듈과 접착 모듈(s_solids/bond.py)이 물성에서 정한다."""
import numpy as np
from ..w_world.world import World
from ..i_interface.puppet import Puppet
from ..i_interface import body_spec as bs
from . import exp01, exp05, exp11
from .common import prism
from .exp01 import step, TOP, STICK_AT, mat_quat

BENCH = (0.22, 0.74, -0.45, 0.42)
FIRE_AT = np.array([0.50, 0.30]); RESIN = (0.015, 0.012, 0.003)            # 송진 판 반변(3 × 2.4 × 0.6 cm, 약 4.6 g): 날이 얹혀 기울지 않게 자루 끝을 덮는다
HANDLE_AT = exp11.HANDLE_AT; HANDLE = exp11.HANDLE
BLADE_AT = np.array([0.36, -0.38])


def build(seed=0, threads=4):
    w = World(seed=seed, threads=threads, air=dict(half=8.0, height=6.0)); k = w.add_agent(*exp01.HOME)
    x0, x1, y0, y1 = BENCH
    w.add_object('granite', 'box', [(x1 - x0) / 2, (y1 - y0) / 2, TOP / 2], [(x0 + x1) / 2, (y0 + y1) / 2, TOP / 2], static=True)
    SX, SY, SH = 0.006, 0.04, 0.30
    for cx, cy, hx, hy in ((STICK_AT[0] - SX / 2 - 0.0055, STICK_AT[1], 0.005, SY / 2 + 0.01), (STICK_AT[0] + SX / 2 + 0.0055, STICK_AT[1], 0.005, SY / 2 + 0.01),
                           (STICK_AT[0], STICK_AT[1] - SY / 2 - 0.0055, SX / 2 + 0.0005, 0.005), (STICK_AT[0], STICK_AT[1] + SY / 2 + 0.0055, SX / 2 + 0.0005, 0.005)):
        w.add_object('granite', 'box', [hx, hy, 0.04], [cx, cy, TOP + 0.04], static=True)
    plank = w.add_object('wood', 'hull', prism((SX, SY), (SX, SY), SH), [*STICK_AT, TOP + 0.0005])
    w.add_object('granite', 'box', list(exp11.STOP_HALF), [*exp11.STOP_AT, TOP + exp11.STOP_HALF[2]], static=True)
    L, Wd, Hh = HANDLE
    handle = w.add_object('wood', 'hull', prism((L, Wd), (L, Wd), Hh), [*HANDLE_AT, TOP + 0.0005])
    P = np.array([[-0.055, y, zz] for y in (-0.02, 0.02) for zz in (0.0, 0.007)] + [[0.0, y, 0.002] for y in (-0.02, 0.02)])   # EXP11 날: 날은 +x 끝
    blade = w.add_object('flint', 'hull', P, [BLADE_AT[0] + 0.0275, BLADE_AT[1], TOP + 0.0005], sleep_allowed=False)
    Vb, _ = w.mesh_world(blade); edge = tuple(int(i) for i in np.nonzero(np.abs(Vb[:, 0] - Vb[:, 0].max()) < 1e-6)[0][:2])
    fuel, bed = exp05.hearth(w, FIRE_AT, th=0.03, side=False)
    plate = w.add_object('granite', 'box', [0.04, 0.07, 0.006], [*FIRE_AT, bed + 0.0065], static=True)   # 받침돌에 걸친 돌판(송진을 데운다)
    resin = w.add_object('resin', 'box', list(RESIN), [*FIRE_AT, bed + 0.013 + RESIN[2] + 0.0005])
    p = Puppet(w, k)
    sc = dict(world=w, puppet=p, k=k, stick=plank, plank=plank, handle=handle, blade=blade, edge=edge, fuel=fuel, resin=resin, plate=plate)
    step(sc, p.wait(0.5))
    return sc


def place(sc, rec, obj, goal, key, h=1, lift=0.12):
    """쥔 물체를 들어 바닥 가운데가 goal(x, y, 바닥 z)에 오게 내려놓고 손을 든다(EXP05 carry_to_fire와 같은 꼴)."""
    w, p = sc['world'], sc['puppet']
    x, q, _ = p.hand_pose(h); yield from p.goto(h, x + [0, 0, lift], q=q, T=0.6)
    yield from aim(sc, obj, goal, q, h)
    p.release(h); yield from p.wait(0.3)
    x, q, _ = p.hand_pose(h); yield from p.goto(h, x + [0, 0, 0.10], q=q, T=0.5)
    V, _ = w.mesh_world(obj); rec[key] = float(np.linalg.norm(np.array([*V[:, :2].mean(0), V[:, 2].min()]) - goal))


def aim(sc, obj, goal, q, h, above=0.05):
    """쥔 물체의 바닥 가운데를 goal 위 above로 옮겨 눈으로 보며 두 번 맞춘 뒤(손 자세 오차), goal 2 mm 위까지 내린다."""
    w, p = sc['world'], sc['puppet']; goal = np.asarray(goal, float)
    def rel():
        V, _ = w.mesh_world(obj); x, _, _ = p.hand_pose(h); return x - np.array([*V[:, :2].mean(0), V[:, 2].min()])
    yield from p.goto(h, goal + [0, 0, above] + rel(), q=q, T=1.0)
    for _ in range(2):
        V, _ = w.mesh_world(obj); err = np.array([*V[:, :2].mean(0), V[:, 2].min()]) - (goal + [0, 0, above])
        x, _, _ = p.hand_pose(h); yield from p.goto(h, x - err, q=q, T=0.4); yield from p.wait(0.2)
    V, _ = w.mesh_world(obj); err = np.array([*V[:, :2].mean(0), V[:, 2].min()]) - goal; x, _, _ = p.hand_pose(h)
    yield from p.goto(h, x - err + [0, 0, 0.002], q=q, T=0.6)


def heat_resin(sc, rec, T=368.15, max_s=300.0):
    """장작에 불을 붙이고 송진 판 열량 평균이 T가 될 때까지 기다린다."""
    w, p = sc['world'], sc['puppet']
    rec['ignite_s'] = exp05.ignite(w, sc['fuel'][:2]); t = 0.0
    while t < max_s:
        yield from p.wait(1.0); t += 1.0
        hb = w.heat.bodies.get(sc['resin'])
        if hb is not None and hb.mean_T() >= T: break
    rec['heat_s'] = t; rec['resin_T'] = w.heat.bodies[sc['resin']].mean_T()


def press_blade(sc, rec, push=0.015, seconds=1.0, h=1):
    """쥔 날을 송진 위에 놓고(놓기 전에) 손 목표를 push 아래로 두어 누른다(강성 3 kN/m × push ≈ 45 N)."""
    w, p = sc['world'], sc['puppet']
    L = HANDLE[0]; end = HANDLE_AT[0] + L / 2
    Vr, _ = w.mesh_world(sc['resin']); goal = np.array([end + 0.02 - 0.0275, HANDLE_AT[1], Vr[:, 2].max()])   # 날이 자루 끝에서 2 cm 내민다
    x, q, _ = p.hand_pose(h); yield from p.goto(h, x + [0, 0, 0.12], q=q, T=0.6)
    yield from aim(sc, sc['blade'], goal, q, h); yield from p.wait(0.3)
    x, q, _ = p.hand_pose(h); Vb, _ = w.mesh_world(sc['blade']); Vr, _ = w.mesh_world(sc['resin'])
    gap = Vb[:, 2].min() - Vr[:, 2].max()                                    # 날 밑면이 송진 윗면보다 이만큼 위다(손 자세 오차)
    for i in range(int(seconds / 0.01)):                                     # C 대용의 L1 누르기(B 실행기로는 이음이 하나만 생겼다: 열린 문제, ARCHITECTURE 15.12절)
        p.set_hand(h, x - [0, 0, (gap + push) * min(1.0, (i + 1) / 20)], q_world=q); yield
    rec['pend_after_press'] = len(w.bonds.pend)
    p.release(h); yield from p.wait(0.3)
    x, q, _ = p.hand_pose(h); yield from p.goto(h, x + [-0.05, 0.05, 0.12], q=q, T=0.6)


def cure(sc, rec, max_s=900.0):
    """송진이 식어 굳을 때까지(이음 둘: 송진–날, 송진–자루) 기다린다."""
    w, p = sc['world'], sc['puppet']; t = 0.0
    while t < max_s and (w.bonds.pend or len(w.bonds.joints) < 2):
        yield from p.wait(1.0); t += 1.0
    rec['cure_s'] = t; rec['joints'] = len(w.bonds.joints); rec['joint_F'] = [j['F'] for j in w.bonds.joints.values()]


def joined(w):
    return len(w.bonds.joints) >= 2


def overload(sc, rec, push=0.12, h=1, gap=0.03):
    """자루 끝을 손바닥(손 끝면, 손 −z)으로 받쳐 날 끝을 멈춤 돌의 −x 면에 민다. 이음 상한을 넘으면 날이 떨어진다.
    자루를 위에서 쥔 채 축 방향으로 밀면 손이 마찰 한계(200 N, A123)에서 먼저 미끄러진다(이음은 265 N). 사람도 세게 밀 때는
    자루 끝을 손바닥에 댄다: 그 힘은 손바닥 압축이라 뼈가 받친다(A34). 그래서 도구를 작업대에 날 끝이 돌 gap 앞에 오게 x로 눕혀 놓고,
    손을 수평으로(손 −z = +x) 자루 끝 뒤에 대어 쥔 뒤 민다."""
    w, p = sc['world'], sc['puppet']
    def edge_mid():
        V, _ = w.mesh_world(sc['blade']); return (V[rec['edge'][0]] + V[rec['edge'][1]]) / 2
    face = np.array([exp11.STOP_AT[0] - exp11.STOP_HALF[0], exp11.STOP_AT[1], TOP + 0.05])
    yield from exp01.route(p, (BENCH[0] - 0.20, exp11.STOP_AT[1] + bs.SHOULDER['y'], 0.0))
    V, _ = w.mesh_world(sc['handle'])
    yield from place(sc, rec, sc['handle'], np.array([face[0] - gap - (edge_mid()[0] - V[:, 0].mean()), face[1], TOP]), 'tool_off')
    V, _ = w.mesh_world(sc['handle']); butt = V[V[:, 0] < V[:, 0].min() + 0.003].mean(0)
    q = mat_quat(np.array([[0, 0, -1.0], [0, 1, 0], [1, 0, 0]]))         # 손 x = 위, 손 y = 세계 y, 손 z = −x(손바닥 −z가 +x를 본다): 손 폭 5 cm가 수평이라 널 소켓 옆을 지난다
    hz = TOP + bs.HAND['half'][0] + 0.008                                   # 손 옆면이 작업대에서 8 mm 뜬다
    x0 = np.array([butt[0] - bs.HAND['half'][2] - 0.04, butt[1], hz])
    x, qh, _ = p.hand_pose(h); yield from p.goto(h, [x0[0], x0[1], x[2]], q=q, T=0.8)
    yield from p.goto(h, x0, q=q, T=0.6)
    for i in range(1, 121):                                                # 수평으로 다가가며 틱마다 쥐기(5 mm 안이면 쥔다)
        p.set_hand(h, x0 + [0.045 * i / 120, 0, 0], [0.045 / 1.2, 0, 0], q); p.grip(h); yield
        if p.held(h) == w.objects[sc['handle']]['body']: break
        if p.held(h) is not None: p.release(h)
    p.hold(h); yield from p.wait(0.1)
    rec['butt_gripped'] = p.held(h) == w.objects[sc['handle']]['body']
    from ..b_body import l2 as L2                                          # 밀기는 B 누르며 움직이기 실행기(BM3): 날 끝을 +x로 K × (2 cm + push), 구동기 상한 300 N
    F = min(bs.DRIVE['Fmax'], L2.K * (0.02 + push))
    def rel():                                                             # 자루 좌표에서 본 날 중심
        Rh, xh = w.body_frame(sc['handle']); return Rh.T @ (w.body_frame(sc['blade'])[1] - xh)
    rel0 = rel()
    for _ in p.l2(L2.PRESS, [*p.to_body(face), 0, 0, 0, F, 1.5, 1, *p.in_hand(edge_mid(), h), *p.dir_body([1.0, 0, 0]), 0], h):
        yield
        if not joined(w) or p.held(h) is None: break
    rec['overload_released'] = not joined(w); rec['edge_gap'] = float(face[0] - edge_mid()[0])   # 풀린 때 날 끝과 돌 면 사이(m)
    x, q, _ = p.hand_pose(h); yield from p.goto(h, x - [0.10, 0, -0.05], q=q, T=0.6); yield from p.wait(1.0)
    rec['blade_shift'] = float(np.linalg.norm(rel() - rel0))              # 밀기 전부터 끝까지 날이 자루 안에서 밀려난 거리(이음이 실제로 풀렸다)


def script(sc, rec):
    """EXP12 전체: 송진 데우기 → 송진을 자루 끝에 → 날을 얹어 누르기 → 굳기 → 자루를 쥐어 널 자르기 → 과하중."""
    w, p = sc['world'], sc['puppet']; rec['edge'] = sc['edge']
    yield from heat_resin(sc, rec)
    yield from exp01.route(p, (BENCH[0] - 0.22, FIRE_AT[1] + 0.22, 0.0))
    yield from exp01.pick(sc, rec, sc['resin'])
    if not rec['picked']: rec['stop'] = 'resin_pick'; return
    L, _, Hh = HANDLE; end = HANDLE_AT[0] + L / 2
    yield from exp01.route(p, (BENCH[0] - 0.22, HANDLE_AT[1] + 0.22, 0.0))
    yield from place(sc, rec, sc['resin'], np.array([end - RESIN[0] - 0.002, HANDLE_AT[1], TOP + 0.0005 + Hh]), 'resin_off')
    yield from exp01.pick(sc, rec, sc['blade'])
    if not rec['picked']: rec['stop'] = 'blade_pick'; return
    rec['resin_T_at_press'] = w.heat.bodies[sc['resin']].mean_T()
    yield from press_blade(sc, rec)
    yield from cure(sc, rec)
    if not joined(w): rec['stop'] = 'cure'; return
    yield from exp11.grip_handle(sc, rec)
    if not rec['picked']: rec['stop'] = 'handle_pick'; return
    x, q, _ = p.hand_pose(1); yield from p.goto(1, x + [0, 0, 0.12], q=q, T=0.5)
    tx = p.torso()[0]; yield from p.goto(1, [tx[0] + 0.15, x[1], x[2] + 0.12], q=q, T=0.8)
    yield from exp01.route(p, (BENCH[0] - 0.34, STICK_AT[1] + 0.18, 0.0))
    rec['joined_before_cut'] = joined(w)
    yield from exp01.saw(sc, rec, sc['blade'], strokes=300, press=0.03, amp=0.03, force=45.0)   # 묶인·붙인 날 톱질도 B 실행기(BM3)
    rec['joined_after_cut'] = joined(w); rec['held_after_cut'] = p.held(1) == w.objects[sc['handle']]['body']
    if rec.get('cut_s') is None: rec['stop'] = 'cut'; return
    yield from overload(sc, rec)
    rec['separation'] = exp11.separation(w, sc)
