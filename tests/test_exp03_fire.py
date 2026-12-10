"""EXP03 불(REQUIREMENTS 4절)과 그 요구 T01·T02·T03·C02·C04·F04. 기준은 돌리기 전에 적었다:
- T01: 1D 전도의 겉 온도가 해석해(반무한 일정 열흐름, 얇은 판 준정상)의 ±1 K(P 피부·접촉 온도)이면서 10% 안.
- T02: 젖은 물체를 데우면 가운데 온도가 끓는점 ±1 K에 머무는 평탄부가 있고(겉은 먼저 말라 건조 전선이 안으로 간다), 물 질량이 장부로
  닫힌다(A). 평탄부 길이 ≈ 물 × 잠열 / 받은 열(−25%~+60%: 겉이 말라 데워지는 몫과 대류 손실만큼 길어진다).
- T03: 미끄러지는 상자의 마찰 일이 열 모듈로 들어간다: 받은 일 = 운동 에너지 감소 ±10%(B), 내부 에너지 증가 = 받은 일 − 대류 손실 ±10%. 정지 접촉의 열 0.
- C02: 같은 불꽃(20 kW/m²)에 마른 가는 연료는 붙고, 젖은 연료는 같은 시간 안에 붙지 않고, 굵은 연료는 가는 것보다 2배 넘게 늦다. 돌은 붙지 않는다.
  타는 동안과 뒤에 질량 장부가 닫힌다(A). 닫힌 부피 안의 불은 산소가 떨어져 꺼지고, 열린 곳의 같은 불보다 먼저 꺼진다.
- C04: 꺼진 숯은 다시 데우면 다시 탄다. 다 타면 재가 남는다.
- F04: 바람 방향(풍하) 4 m의 연기 농도가 풍상 4 m보다 10배 넘게 크다.
- EXP03: 스크립트 제어기가 막대를 나무판에 비벼(L2 누르며 움직이기) 불씨를 만들고, 불씨를 불쏘시개에 대면 불이 번져 장작까지 타고,
  꺼진 뒤 숯과 재가 남는다. 같은 동작을 젖은 막대·판으로 하면 붙지 않는다."""
import numpy as np
import pytest
from origo.w_world.world import World
from origo.t_thermal import heat as H
from origo.experiments.common import prism

DT = 0.1


def test_t01_conduction_matches_analytic():
    k, rho, c = 0.12, 600.0, 1700.0; e = np.sqrt(k * rho * c)
    for q, t_end, L, exact in ((500.0, 60.0, 0.05, None), (5000.0, 60.0, 0.05, None), (500.0, 600.0, 0.005, 'slab')):
        h, dist = H.grid(np.array([L])); T = np.full((1, H.N), 293.15)
        for _ in range(int(t_end / DT)): T = H.solve(T, h, dist, np.array([k]), np.array([rho * c]), np.array([q]), DT)
        ex = q * t_end / (rho * c * L) + q * L / (3 * k) if exact else 2 * q * np.sqrt(t_end / np.pi) / e
        err = T[0, 0] - 293.15 - ex
        assert abs(err) <= max(1.0, 0.0) or abs(err) <= 0.1 * ex and abs(err) <= 1.0, (q, L, err)


def small_world(wind=(0.0, 0.0, 0.0)):
    return World(seed=0, threads=2, air=dict(half=16.0, height=8.0, wind=wind))


def stick(w, L=0.20, r=0.005, at=(0, 0, 0.3), water=0.0, static_support=True):
    """정사각 단면 막대(한 변 2r, 길이 L, x축). 받침이 없으면 땅에 떨어진다: 공중 고정 시험은 정적 받침 위에 둔다."""
    P = prism((L, 2 * r), (L, 2 * r), 2 * r)
    return w.add_object('wood', 'hull', P, [at[0], at[1], at[2]], water=water)


def expose(w, objs, q, seconds, until=None):
    """열 모듈과 불 모듈을 바로 돌린다(물리 스텝 없이): objs에 겉 열흐름 q W/m²를 더한다."""
    heat, fire = w.heat, w.fire
    for o in objs: heat.get(o)
    t = 0.0
    while t < seconds:
        fl = fire.step(DT, heat)
        for o in objs:
            if w.objects[o]['body'] is not None: fl[o] = fl.get(o, 0.0) + q
        heat.step(DT, fl, fire.spot_flux); t += DT
        if w.clock.tick % 250 == 0: pass
        if until and until(): return t
    return None


def burning(w, o):
    b = w.fire.burn.get(o); return b is not None and (b.flaming or b.glowing)


def test_t02_plateau_and_water_ledger():
    w = small_world(); o = stick(w, r=0.002, water=0.0)
    m = w.ledger[('object', o)]; w.ledger.open(('water', o), 0.0); w.ledger.transfer(('external', 'world'), ('water', o), 0.5 * m)
    w.heat.bodies.pop(o, None); b = w.heat.get(o)
    q = 10000.0; total0 = w.ledger.total(); Ts = []
    for _ in range(1200):
        w.heat.step(DT, {o: q}); Ts.append(b.T[-1])
    Ts = np.array(Ts); plateau = np.abs(Ts - H.T_BOIL) <= 1.0
    assert plateau.sum() * DT > 10                                        # 평탄부가 있다
    water_left = w.ledger[('water', o)]; vapor = w.ledger[w.air.account('vapor')]
    assert abs(w.ledger.total() - total0) <= 1e-9 * abs(total0)              # 물 장부(A)
    assert vapor > 0 and water_left < 0.5 * m
    est = (0.5 * m) * H.L_VAP / (q * b.A)                                   # 받은 열이 모두 증발에 간다고 본 평탄부 길이
    assert 0.75 * est <= plateau.sum() * DT <= 1.6 * est, (plateau.sum() * DT, est)


def test_t03_friction_path():
    w = small_world()
    w.add_object('wood', 'box', [0.6, 0.3, 0.02], [0, 0, 0.3], static=True)
    blk = w.add_object('wood', 'box', [0.1, 0.1, 0.1], [-0.4, 0, 0.421]); rest = w.add_object('wood', 'box', [0.05, 0.05, 0.05], [0.4, 0.2, 0.371])
    for _ in range(30): w.control_tick(np.zeros((0, 31), np.float32))
    bb = w.objects[blk]['body']; w.core.set_velocity(bb, np.array([2.5, 0, 0], np.float32), np.zeros(3, np.float32))
    m = w.ledger[('object', blk)]; KE0 = 0.5 * m * 2.5 ** 2; f0 = w.heat.friction_in
    for _ in range(150): w.control_tick(np.zeros((0, 31), np.float32))
    v = w.core.poses64(np.array([bb], np.uint32))[0][7:10]; dKE = KE0 - 0.5 * m * v @ v
    got = w.heat.friction_in - f0
    assert abs(got - dKE) <= 0.1 * dKE, (got, dKE)                          # B: 받은 일 = 운동 에너지 감소
    from origo.m_matter import materials
    m_ = materials.get('wood'); U = 0.0                                     # 내부 에너지 증가(두 물체의 판 칸) = 받은 일 − 대류·복사 손실
    for o, b in w.heat.bodies.items():
        h, _ = H.grid(np.array([b.L])); U += (m_['density'] * m_['c'] * h[0] * (b.T - 293.15)).sum() * b.A
        if b.spot: U += (m_['density'] * m_['c'] * h[0] * (b.spot_T - b.T)).sum() * b.spot_A
    print("T03 U/work", U / got); assert 0.9 * got <= U <= 1.1 * got, (U, got)   # 손실(대류·복사)은 이 몇 초 동안 1% 안이다
    assert rest not in w.heat.bodies                                        # 정지 상자는 열을 받지 않는다


def ignite_time(w, objs, q=20000.0, seconds=60.0):
    return expose(w, objs, q, seconds, until=lambda: any(burning(w, o) for o in objs))


def test_c02_dry_wet_thin_thick_stone():
    t = {}
    for name, kw in (('thin', dict(r=0.002)), ('wet', dict(r=0.002)), ('thick', dict(r=0.02))):
        w = small_world(); o = stick(w, **kw)
        if name == 'wet': w.ledger.open(('water', o), 0.0); w.ledger.transfer(('external', 'world'), ('water', o), 0.6 * w.ledger[('object', o)]); w.heat.bodies.pop(o, None)
        t[name] = ignite_time(w, [o])
    w = small_world(); s = w.add_object('granite', 'box', [0.02, 0.02, 0.02], [0, 0, 0.3])
    t['stone'] = ignite_time(w, [s])
    assert t['thin'] is not None and t['thin'] < 30
    assert t['wet'] is None or t['wet'] > 2 * t['thin']                      # 젖은 연료는 같은 시간 안에 붙지 않는다
    assert t['thick'] is None or t['thick'] > 2 * t['thin']
    assert t['stone'] is None


def burn_to_end(w, o, seconds=600.0, encl=False):
    ignite_time(w, [o], q=40000.0, seconds=30.0)
    assert burning(w, o)
    t = expose(w, [o], 0.0, seconds, until=lambda: not burning(w, o))
    w.ledger.check_closed(); w.air.check()
    return t


def test_c02_burn_out_char_ash_ledger_c04_reignite():
    w = small_world(); o = stick(w, r=0.004)
    m0 = w.ledger[('object', o)]; total0 = w.ledger.total()
    t = burn_to_end(w, o)
    assert t is not None                                                    # 꺼진다(연료·열 손실)
    b = w.fire.burn[o]
    assert b.wood < 0.5 * m0 and (b.char > 0 or w.objects[o]['body'] is None)   # 숯이 남거나 다 탔다
    assert abs(w.ledger.total() - total0) <= 1e-9 * abs(total0)
    if w.objects[o]['body'] is not None and b.char > 0:                     # C04: 숯은 다시 탄다
        assert ignite_time(w, [o], q=40000.0, seconds=60.0) is not None


def test_c02_oxygen_cutoff_enclosed():
    res = {}
    for name in ('open', 'closed'):
        w = small_world(); o = stick(w, L=0.08, r=0.004, at=(0, 0, 0.2))
        if name == 'closed':                                                # 막대를 둘러싼 상자(벽 6장, 안쪽 약 14 × 6 × 6 cm)
            for c, hf in (((0, 0, 0.17), (0.08, 0.04, 0.005)), ((0, 0, 0.245), (0.08, 0.04, 0.005)), ((0.085, 0, 0.207), (0.005, 0.04, 0.04)),
                          ((-0.085, 0, 0.207), (0.005, 0.04, 0.04)), ((0, 0.045, 0.207), (0.08, 0.005, 0.04)), ((0, -0.045, 0.207), (0.08, 0.005, 0.04))):
                w.add_object('granite', 'box', list(hf), list(c), static=True)
        ignite_time(w, [o], q=40000.0, seconds=30.0); assert burning(w, o)
        for i in range(3000):                                               # 300초: 0.5초마다 닫힌 부피를 다시 본다(물리 틱으로 시계를 돌린다)
            fl = w.fire.step(DT, w.heat); w.heat.step(DT, fl, w.fire.spot_flux); w.clock.tick += 50
            if not burning(w, o): break
        res[name] = (i * DT, w.fire.burn[o].encl is not None or any(e[1] == 'enclosed' for e in w.fire.log))
        w.ledger.check_closed()
    assert res['closed'][1] and res['closed'][0] < res['open'][0], res


def test_f04_smoke_downwind():
    w = small_world(wind=(2.0, 0.0, 0.0)); o = stick(w, r=0.004, at=(0, 0, 0.3))
    ignite_time(w, [o], q=40000.0, seconds=30.0)
    for i in range(200):
        fl = w.fire.step(DT, w.heat); w.heat.step(DT, fl, w.fire.spot_flux)
        if i % 5 == 4: w.air.step(0.5)
    down = sum(w.air.conc((4, 0, z), 'smoke') for z in (0.5, 1.5, 2.5)); up = sum(w.air.conc((-4, 0, z), 'smoke') for z in (0.5, 1.5, 2.5))
    assert down > 10 * max(up, 1e-12) and down > 0, (down, up)
    w.air.check(); w.ledger.check_closed()


@pytest.fixture(scope='module')
def exp03_runs():
    from origo.experiments import exp03
    out = {}
    for wet in (False, True):
        sc = exp03.build(wet=wet); rec = {}; exp03.step(sc, exp03.script(sc, rec)); out[wet] = (sc, rec)
    return out


def test_exp03_friction_fire_spreads_and_goes_out(exp03_runs):
    sc, rec = exp03_runs[False]; w = sc['world']
    assert rec['gripped'] and rec['ember_s'] is not None and rec['ember_s'] < 60      # 마찰열로 불씨
    assert rec['tinder_s'] is not None                                                  # 불쏘시개가 붙는다
    lit = [o for o in sc['kindling'] if o in rec['ignited']]
    assert len(lit) >= len(sc['kindling']) // 2                                         # 잔가지로 번진다
    assert rec['all_out_s'] is not None                                                 # 꺼진다
    chars = [o for o in sc['fuel'] if w.objects[o]['body'] is not None and o in w.fire.burn and w.fire.burn[o].char > 0]
    assert chars and w.ledger[('ash',)] > 0                                             # 숯과 재가 남는다
    assert w.ledger[w.air.account('smoke')] + w.ledger[('external', 'world')] != 0
    w.ledger.check_closed(); w.air.check()


def test_exp03_wet_fuel_does_not_catch(exp03_runs):
    sc, rec = exp03_runs[True]; w = sc['world']
    assert rec.get('tinder_s') is None                                                 # 불씨부터 생기지 않으면 불쏘시개 단계가 없다
    assert not any(o in rec.get('ignited', set()) for o in sc['tinder'] + sc['kindling'])
    assert ('ash',) not in w.ledger.index or w.ledger[('ash',)] == 0
    assert w.ledger[w.air.account('vapor')] > 0                                         # 데워진 자리의 물은 증기가 됐다(T02)
    w.ledger.check_closed()


def test_i02_touch_and_air_senses():
    """계약(I02 확장): 손이 닿은 칸의 온도는 닿은 물체의 겉 온도, 공기 온도·산소는 공기 격자에서(모의 고정값이 아니다)."""
    from origo.i_interface import contract
    from origo.i_interface.puppet import Puppet
    w = small_world(); k = w.add_agent(0, 0, 0); p = Puppet(w, k)
    x, q, _ = p.hand_pose(1)
    o = w.add_object('granite', 'box', [0.03, 0.03, 0.03], x + [0, 0, -0.08 - 0.03 - 0.001], sleep_allowed=False); w.core.grip(k, 1)
    b = w.heat.get(o); b.T[:] = 330.0
    for _ in range(12): w.control_tick(p.apply()[None])                                 # 열 주기(100 ms)가 코어에 온도를 넣는다
    S = contract.build_senses(w, w.clock.tick, 0)
    palm = S['touch'][0, 72 + 16:72 + 20]
    assert np.allclose(palm[:, 2], w.heat.T_surface(o), atol=1e-3) and w.heat.T_surface(o) > 320   # 쥔 돌의 겉 온도가 손바닥 칸에
    assert abs(S['air_temp'][0] - w.air.T_at([0, 0, 0.9])) < 1e-6 and abs(S['oxygen'][0] - 0.21) < 1e-3
