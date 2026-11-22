"""EXP06 농경(REQUIREMENTS 4절, G01 G02 F03 O03): 씨앗을 심고 물을 주어 기르고 거둔다.
흐름(위임 결정 A68): 개체가 없는 세계를 파종 철(5월 중순)까지 빨리감기(P06) → 개체가 들어와 작업대의 씨앗을 쥐고 돌아서서 쪼그려(M9, A69) 땅에 놓는다 →
작업대의 물그릇 테를 쥐어 씨앗 위에서 기울여 붓는다(고인 물을 씨앗이 먹는다) → 그릇을 내려놓고 개체가 떠난다(B 연결 끝) →
빨리감기로 식물이 자라 여문다(한 시간 스텝: 날씨·해·흙·식물) → 개체가 돌아와 쪼그려 줄기 끝의 씨앗을 쥐고 당겨 꼭지를 끊는다(거둠).
스크립트 제어기는 B 명령(몸통 속도·자세, 손 목표, 쥐기)만 낸다. 자람·여묾·꼭지는 날씨·흙·식물 모듈이 물성과 형상에서 계산한다."""
import numpy as np
from ..w_world.world import World
from ..i_interface.puppet import Puppet, axis_angle, qmul
from ..i_interface import body_spec as bs
from ..g_ecology.plants import seed_points
from ..o_optics.scene import quat_mat
from .common import box_bowl
from .exp01 import step, TOP, HOME, pick

BENCH = (0.22, 0.74, -0.45, 0.25)
SEED_AT = np.array([0.40, -0.30]); BOWL_AT = np.array([0.50, 0.05])
SOW_DAYS = 45                     # 4월 1일 9시 + 45일 = 5월 16일(콩을 심는 때, 어림)
PLOT_STAND = (-0.55, -0.05, np.pi)   # 심을 때 서는 곳(작업대 반대쪽을 본다)
BOWL = dict(a=0.18, H=0.09, t=0.008, water=2.0)


def body_point(p, v):
    """몸통 기준 점 v(앞 x, 왼쪽 y, 위 z)의 세계 좌표."""
    c, q = p.torso(); return c + quat_mat(np.asarray(q, float)[None])[0] @ np.asarray(v, float)


def build(seed=0, threads=4, sow_days=SOW_DAYS, climate=None):
    w = World(seed=seed, threads=threads, climate=climate)
    w.fast_forward(24 * sow_days)                                                # 개체가 없는 세계(P06)
    x0, x1, y0, y1 = BENCH
    w.add_object('granite', 'box', [(x1 - x0) / 2, (y1 - y0) / 2, TOP / 2], [(x0 + x1) / 2, (y0 + y1) / 2, TOP / 2], static=True)
    sd = w.add_object('seed', 'hull', seed_points(w_seed_half()), [*SEED_AT, TOP + 0.0055], q=[np.cos(np.pi / 4), np.sin(np.pi / 4), 0, 0])   # 눕혀 둔다
    parts, inner = box_bowl(BOWL['a'], BOWL['H'], BOWL['t'])
    bowl = w.add_object('wood', 'compound', parts, [*BOWL_AT, TOP + 0.0005])
    w.water.containers.add(bowl, inner)
    w.water.containers.pour_in(bowl, BOWL['water'], ('external', 'world'))
    k = w.add_agent(*HOME); p = Puppet(w, k)
    sc = dict(world=w, puppet=p, k=k, seed=sd, bowl=bowl)
    step(sc, p.wait(0.8))
    return sc


def w_seed_half():
    from ..m_matter import materials
    return materials.get('seed')['plant']['seed_half']


def hand_down(p):
    """손바닥이 아래를 보는 손 자세(몸통 yaw)."""
    return np.asarray(p.torso()[1], float)


def sow(sc, rec, h=1):
    """작업대의 씨앗을 쥐고 돌아서서 쪼그려 몸 앞 0.28 m 땅에 놓는다."""
    w, p = sc['world'], sc['puppet']
    yield from pick(sc, rec, sc['seed'], h=h)
    rec['seed_picked'] = rec['picked']
    if not rec['picked']: return
    x, q, _ = p.hand_pose(h); yield from p.goto(h, x + [0, 0, 0.10], q=q, T=0.5)
    yield from p.goto(h, body_point(p, [0.20, -0.25, -0.10]), q=hand_down(p), T=0.6)        # 몸 쪽으로 당겨 든다(걸을 때 작업대에 걸리지 않게)
    yield from p.walk_to(*PLOT_STAND)
    yield from p.squat(True)
    spot = body_point(p, [0.28, -0.22, 0.0]); spot[2] = 0.0; rec['spot'] = spot
    V, _ = w.mesh_world(sc['seed']); x, _, _ = p.hand_pose(h); off = V[:, 2].min() - x[2]
    q = hand_down(p)
    yield from p.goto(h, [spot[0], spot[1], 0.06 - off], q=q, T=0.8)
    yield from p.goto(h, [spot[0], spot[1], 0.004 - off], q=q, T=0.5)
    p.release(h); yield from p.wait(0.3)
    x, _, _ = p.hand_pose(h); yield from p.goto(h, x + [0, 0, 0.12], q=q, T=0.5)
    yield from p.squat(False)
    yield from p.wait(0.5)
    V, _ = w.mesh_world(sc['seed']); rec['seed_on_ground'] = bool(V[:, 2].min() < 0.003 and np.hypot(*(V.mean(0)[:2] - spot[:2])) < 0.05)


def water_seed(sc, rec, h=1, tilt=1.1):
    """작업대로 돌아가 물그릇의 앞 벽 테를 쥐어 들고, 씨앗 위로 가져가 벽을 축으로 손을 기울여 붓는다. 그릇은 땅에 내려놓는다."""
    w, p = sc['world'], sc['puppet']; con = w.water.containers
    yield from p.walk_to(*HOME)
    o = sc['bowl']; V, _ = w.mesh_world(o); c = V.mean(0); a, t = BOWL['a'], BOWL['t']
    wall = np.array([c[0] - a / 2 - t / 2, c[1]])                                       # 개체 쪽(−x) 벽 가운데
    q = qmul(hand_down(p), axis_angle([0, 0, 1], np.pi / 2))                            # 손 x축 = 벽 방향(세계 y)
    top = V[:, 2].max()
    yield from p.goto(h, [wall[0], wall[1], top + bs.HAND['half'][2] + 0.05], q=q, T=0.8)
    x0 = np.array([wall[0], wall[1], top + bs.HAND['half'][2] + 0.05])
    for i in range(1, 121):
        p.set_hand(h, x0 - [0, 0, 0.065 * i / 120], q_world=q); p.grip(h); yield
        if p.held(h) == w.objects[o]['body']: break
        if p.held(h) is not None: p.release(h)
    p.hold(h); yield from p.wait(0.2)
    rec['bowl_picked'] = p.held(h) == w.objects[o]['body']
    if not rec['bowl_picked']: return
    rec['bowl_water0'] = w.ledger[con.account(o)]
    x, q, _ = p.hand_pose(h); yield from p.goto(h, x + [0, 0, 0.18], q=q, T=1.0)              # 작업대 위로 들고
    yield from p.goto(h, body_point(p, [0.32, -0.25, 0.20]), q=q, T=1.0)                     # 몸 쪽으로(그릇이 작업대 위에 있게)
    yield from p.walk_to(*PLOT_STAND, vmax=0.4)
    spot = rec['spot']; x, q, _ = p.hand_pose(h); V, _ = w.mesh_world(o); rel = V.mean(0)[:2] - x[:2]
    yield from p.goto(h, [spot[0] - rel[0], spot[1] - rel[1], 0.55], q=q, T=1.2)        # 그릇 가운데를 씨앗 위 높이로
    yield from p.wait(0.5)
    _, R = p.torso(); fwd = quat_mat(np.asarray(R, float)[None])[0][:, 0]
    axis = np.cross([0, 0, 1], fwd)                                                      # 앞으로 기울이는 축(벽 방향)
    s0 = w.ledger[con.account(o)]
    for i in range(1, 151):                                                              # 1.5초에 tilt rad 기울인다
        p.set_hand(h, p.hand_pose(h)[0], q_world=qmul(axis_angle(axis, tilt * min(1.0, i / 120)), q)); yield
    yield from p.wait(2.0)
    rec['poured'] = s0 - w.ledger[con.account(o)]
    for i in range(1, 101):
        p.set_hand(h, p.hand_pose(h)[0], q_world=qmul(axis_angle(axis, tilt * (1 - i / 100)), q)); yield
    yield from p.squat(True)
    goal = body_point(p, [0.30, 0.12, 0.0])[:2]                                         # 그릇 가운데를 씨앗에서 떨어진 왼쪽 앞 땅에
    x, q, _ = p.hand_pose(h); V, _ = w.mesh_world(o); rel = V.mean(0)[:2] - x[:2]
    yield from p.goto(h, [goal[0] - rel[0], goal[1] - rel[1], x[2]], q=q, T=1.0)
    V, _ = w.mesh_world(o); x, _, _ = p.hand_pose(h); drop = V[:, 2].min() - 0.003
    yield from p.goto(h, x - [0, 0, drop], q=q, T=0.8)
    V, _ = w.mesh_world(o); rec['bowl_clear'] = float(np.hypot(*(V.mean(0)[:2] - rec['spot'][:2])))
    p.release(h); yield from p.wait(0.5)
    x, _, _ = p.hand_pose(h); yield from p.goto(h, x + [0, 0, 0.15], q=q, T=0.5)
    yield from p.squat(False)


def leave_and_grow(sc, rec, max_days=160):
    """개체가 떠나고(remove_agent) 물체가 잠들면 식물이 여물 때까지 하루씩 빨리감기한다."""
    w = sc['world']; w.remove_agent()
    for _ in range(3000):
        w.control_tick()
        if not [b for b in w.core.active_ids() if b in w.body_obj]: break
    rec['left_tick'] = w.clock.tick
    for d in range(max_days):
        w.fast_forward(24)
        if w.plants.p and all(r['stage'] == 'mature' for r in w.plants.p.values()): break
    rec['days'] = (w.clock.tick - rec['left_tick']) * 0.002 / 86400


def come_back(sc, h=1):
    """개체가 돌아온다: 식물 앞(몸 앞 0.30 m 오른손 쪽)에 들어온다."""
    w = sc['world']; pid = sorted(w.plants.p)[0]; r = w.plants.p[pid]
    x, y = r['x'] - 0.30, r['y'] + 0.22; k = w.add_agent(x, y, 0.0)
    sc['k'] = k; sc['puppet'] = p = Puppet(w, k); sc['pid'] = pid
    step(sc, p.wait(0.5))


def harvest(sc, rec, h=1):
    """쪼그려 줄기 끝 둘레의 씨앗 하나를 손바닥으로 쥐고 들어 올려 꼭지를 끊는다."""
    w, p = sc['world'], sc['puppet']; pid = sc['pid']
    yield from p.squat(True)
    on = w.plants.attached(pid); rec['attached0'] = len(on)
    if not on: return
    seeds = {w.objects[o]['body'] for o in on}
    top = max(on, key=lambda o: w.mesh_world(o)[0][:, 2].max()); V, _ = w.mesh_world(top); c = V.mean(0); zt = V[:, 2].max()
    q = hand_down(p); x0 = np.array([c[0], c[1], zt + bs.HAND['half'][2] + 0.04])
    x, _, _ = p.hand_pose(h); yield from p.goto(h, [x[0], x[1], x0[2] + 0.06], q=q, T=0.8)     # 먼저 손을 씨앗 송이 위 높이로(지나는 길에 송이를 치지 않게)
    yield from p.goto(h, x0, q=q, T=1.0)
    for i in range(1, 301):                                                              # 2 cm/s로 내리며 쥐기를 시도한다. 손이 막히면(목표보다 5 mm 위) 멈춘다
        tgt = x0 - [0, 0, 0.0002 * i]; p.set_hand(h, tgt, [0, 0, -0.02], q); p.grip(h); yield
        b = p.held(h)
        if b in seeds: break
        if b is not None: p.release(h)
        if p.hand_pose(h)[0][2] - tgt[2] > 0.005: p.hold(h)
    rec['seed_gripped'] = p.held(h) in seeds
    x, q, _ = p.hand_pose(h); yield from p.goto(h, x + [0, 0, 0.15], q=q, T=0.8)
    yield from p.wait(0.3)
    b = p.held(h); rec['held_obj'] = w.body_obj.get(b) if b is not None else None
    yield from p.squat(False)
    rec['attached1'] = len(w.plants.attached(pid))
