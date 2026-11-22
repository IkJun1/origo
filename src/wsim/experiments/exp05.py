"""EXP05 토기(REQUIREMENTS 4절, M04 S01 T02 C04 F01): 점토를 빚어 말리고 구워 물을 담는다. 덜 구우면 샌다.
돌 작업대 위에 젖은 점토 덩이(16각 기둥), 오른손에 돌 공이. 작업대 다른 쪽에 화덕(받침돌 두 줄, 그 사이와 바깥에 두께 4 cm 막대 4 × 2단).
스크립트 제어기(B 명령만): 공이로 덩이 가운데를 눌러 속을 판다(L2 누르며 움직이기) → 공이를 내려놓고 그릇을 쥐어 화덕 받침돌 위에 얹는다(L1).
불붙이기는 EXP03이 보인 마찰 발화 대신 장작 하나에 불꽃 열흐름을 주어 시작한다(같은 불 모듈, 여기서 보는 것은 굽기다).
마름·굽기·스밈은 열·불·점토·용기 모듈이 물성과 형상에서 계산한다(s_solids/clay.py)."""
import numpy as np
from ..w_world.world import World
from ..i_interface.puppet import Puppet
from ..i_interface import body_spec as bs
from .common import prism, lowest_point
from .exp01 import step, TOP, HOME, pick

BENCH = (0.22, 0.74, -0.45, 0.25)
CLAY_AT = np.array([0.40, -0.24]); FIRE_AT = np.array([0.47, 0.06]); REST_AT = np.array([0.30, -0.38])
FUEL_TH, FUEL_L = 0.04, 0.30


def hearth(w, at, th=FUEL_TH, side=True, z0=TOP):
    """화덕: x로 놓인 받침돌 두 줄(그릇이 얹힌다) 사이와 바깥에 막대(두께 th, 길이 30 cm)를 두 단으로 놓는다.
    장작이 타 없어져도 그릇은 받침돌 위에 남는다(장작 위에 얹으면 무너지며 넘어졌다). 반환: 장작 목록, 받침 윗면 높이."""
    H = 2 * (th + 0.0005) + 0.005; fuel = []
    for sy in (-1, 1): w.add_object('granite', 'box', [0.10, 0.005, H / 2], [at[0], at[1] + sy * 0.047, z0 + H / 2], static=True)
    ys = [-0.021, 0.021] + ([-0.075, 0.075] if side else [])
    for j in range(2):
        for y in ys: fuel.append(w.add_object('wood', 'hull', prism((FUEL_L, th), (FUEL_L, th), th), [at[0], at[1] + y, z0 + 0.0005 + (th + 0.0005) * j]))
    return fuel, z0 + H


def build(seed=0, threads=4, fuel_th=FUEL_TH, side=True):
    w = World(seed=seed, threads=threads, air=dict(half=16.0, height=8.0)); k = w.add_agent(*HOME)
    x0, x1, y0, y1 = BENCH
    w.add_object('granite', 'box', [(x1 - x0) / 2, (y1 - y0) / 2, TOP / 2], [(x0 + x1) / 2, (y0 + y1) / 2, TOP / 2], static=True)
    lump = w.clay.add([*CLAY_AT, TOP + 0.0005])
    fuel, bed_top = hearth(w, FIRE_AT, fuel_th, side)
    p = Puppet(w, k)
    x, q, _ = p.hand_pose(1)
    pestle = w.add_object('granite', 'hull', prism((0.024, 0.024), (0.03, 0.03), 0.09), x + [0, 0, -bs.HAND['half'][2] - 0.002 - 0.09], sleep_allowed=False)
    w.core.grip(k, 1)
    sc = dict(world=w, puppet=p, k=k, lump=lump, fuel=fuel, bed_top=bed_top, pestle=pestle)
    step(sc, p.wait(0.8))
    return sc


def pot(w):
    """점토 모듈이 가진 그릇(빚을 때마다 새 물체가 된다)."""
    return next(iter(w.clay.p))


def press(sc, rec, depth=0.04, strokes=12, push=0.035, h=1):
    """쥔 공이 끝을 그릇 가운데에 대고 push만큼 아래 목표(손 강성 3 kN/m × push ≈ 100 N)로 누른 뒤 들기를 되풀이한다.
    속이 depth만큼 깊어지면 멈춘다. 공이 끝은 틱마다 되먹임한다(눈으로 보며 맞춤)."""
    w, p = sc['world'], sc['puppet']
    x, q, _ = p.hand_pose(h); yield from p.goto(h, [max(x[0], 0.15), x[1], TOP + 0.30], q=q, T=0.8)
    for _ in range(strokes):
        o = pot(w); st = w.clay.p[o]
        if st['d'] >= depth: break
        R_, xo = w.body_frame(o); floor = xo + R_ @ [0, 0, st['H'] - st['d']]
        x, q, _ = p.hand_pose(h); off = lowest_point(w, sc['pestle']) - x
        yield from p.goto(h, floor + [0, 0, 0.03] - off, q=q, T=0.6)
        d0 = st['d']
        for i in range(60):                                                       # 0.6 s 누른다
            p.set_hand(h, floor - [0, 0, push * min(1.0, (i + 1) / 20)] - off, q_world=q); yield
            if pot(w) in w.clay.p and w.clay.p[pot(w)]['d'] >= depth: break
        x, q, _ = p.hand_pose(h); yield from p.goto(h, x + [0, 0, 0.06], q=q, T=0.4)
        rec.setdefault('press_d', []).append((d0, w.clay.p[pot(w)]['d']))
    rec['depth'] = w.clay.p[pot(w)]['d']; rec['pestle_held'] = p.held(h) == w.objects[sc['pestle']]['body']


def put_down(sc, h=1):
    """공이를 작업대 빈 곳에 세워 놓는다."""
    w, p = sc['world'], sc['puppet']
    x, q, _ = p.hand_pose(h); lp = lowest_point(w, sc['pestle']); off = lp - x
    yield from p.goto(h, [*REST_AT, TOP + 0.06] - off, q=q, T=0.8)
    yield from p.goto(h, [*REST_AT, TOP + 0.004] - off, q=q, T=0.5)
    p.release(h); yield from p.wait(0.4)
    x, q, _ = p.hand_pose(h); yield from p.goto(h, x + [0, 0, 0.10], q=q, T=0.5)


def carry_to_fire(sc, rec, h=1):
    """그릇 윗면(테)을 손바닥으로 쥐어 들고 화덕 받침돌 위 가운데에 얹는다."""
    w, p = sc['world'], sc['puppet']
    o = pot(w); yield from pick(sc, rec, o, h=h)
    if not rec['picked']: return
    x, q, _ = p.hand_pose(h); yield from p.goto(h, x + [0, 0, 0.12], q=q, T=0.6)
    V, _ = w.mesh_world(o); x, _, _ = p.hand_pose(h); bottom = V[:, 2].min(); c = V.mean(0)
    goal = np.array([FIRE_AT[0], FIRE_AT[1], sc['bed_top'] + 0.004])
    rel = x - np.array([c[0], c[1], bottom])
    yield from p.goto(h, goal + [0, 0, 0.06] + rel, q=q, T=1.0)
    yield from p.goto(h, goal + rel, q=q, T=0.6)
    p.release(h); yield from p.wait(0.5)
    x, q, _ = p.hand_pose(h); yield from p.goto(h, x + [0, 0, 0.12], q=q, T=0.5)
    o = pot(w); V, _ = w.mesh_world(o); rec['on_fire'] = bool(abs(V[:, 2].min() - sc['bed_top']) < 0.02 and np.hypot(*(V.mean(0)[:2] - FIRE_AT)) < 0.05)


def ignite(w, objs, q=40000.0, seconds=20.0):
    """불꽃 열흐름 q를 장작 objs 겉에 줘서 붙인다(EXP03 시험의 expose와 같다). 반환: 붙은 시각 또는 None."""
    for o in objs: w.heat.get(o)
    t = 0.0
    while t < seconds:
        fl = w.fire.step(0.1, w.heat)
        for o in objs: fl[o] = fl.get(o, 0.0) + q
        w.heat.step(0.1, fl, w.fire.spot_flux); t += 0.1
        if any(burning(w, o) for o in objs): return t
    return None


def burning(w, o):
    b = w.fire.burn.get(o); return b is not None and (b.flaming or b.glowing) and w.objects[o]['body'] is not None


def fire_pot(sc, rec, max_s=2400.0, cool_s=60.0):
    """장작을 붙이고 다 탈 때까지 기다린 뒤 식힌다. 그릇의 최고 평균 온도·구운 정도·남은 물을 rec에."""
    w, p = sc['world'], sc['puppet']
    rec['ignite_s'] = ignite(w, sc['fuel'][:len(sc['fuel']) // 2])
    rec['Tmax'] = 0.0; t = 0.0; o = pot(w)
    while t < max_s:
        yield; t += 0.01
        b = w.heat.bodies.get(o)
        if b is not None: rec['Tmax'] = max(rec['Tmax'], float(b.T.mean()))
        if t > 30 and int(t * 100) % 100 == 0 and not any(burning(w, f) for f in sc['fuel']): break
    rec['burn_s'] = t
    yield from p.wait(cool_s)
    st = w.clay.p[o]; rec['s'] = st['s']; rec['material'] = w.objects[o]['material']
    rec['clay_water'] = w.ledger[('water', o)]


def hold_test(w, o, kg=0.1, seconds=60.0):
    """그릇에 물 kg을 붓고(바깥에서) seconds 뒤 남은 비율."""
    w.water.containers.pour_in(o, kg, ('external', 'world')); v0 = w.water.containers.volume(o)
    for _ in range(int(round(seconds / 0.01))): w.control_tick()
    return w.water.containers.volume(o) / v0


def script(sc, rec):
    """EXP05 전체: 빚기 → 공이 내려놓기 → 그릇을 장작 위에 → 굽기(마름 포함) → 식힘."""
    yield from press(sc, rec)
    yield from put_down(sc)
    yield from carry_to_fire(sc, rec)
    if not rec.get('on_fire'): return
    yield from fire_pot(sc, rec)
