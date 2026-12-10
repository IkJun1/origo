"""EXP05 토기(REQUIREMENTS 4절, M04 S01 T02 C04 F01). 기준은 돌리기 전에 적었다(장부 A, 부피 1%):
- 빚기(S01 축약, M02): 스크립트 제어기가 쥔 공이로 젖은 덩이 가운데를 누르면 속이 3.5 cm 넘게 파이고 용기가 된다. 부피를 지킨다
  (바깥 단면 × 높이 − 속 단면 × 깊이 = 처음 부피 ±1%). 질량 장부가 닫힌다. 공이를 놓치지 않는다.
- 같은 힘(100 N)이 마른 덩이(물 5%)와 구운 그릇은 빚지 못한다. 젖은 덩이는 빚는다(항복 응력이 수분·상태에서 나온다).
- 그릇을 들어 화덕 받침 위에 똑바로 얹는다. 불이 붙으면 점토의 물이 증기로 나가고(T02, 처음 물의 1% 밑, 증기 계정이 그만큼 는다),
  구운 정도 s ≥ 0.9, 재료가 구운 점토로 바뀌고 색이 바뀐다(M04, C04).
- 구운 그릇은 물 0.1 L를 60초 동안 95% 넘게 담는다(F01). 작은 불(가는 막대만)에서 덜 구운 그릇(s < 0.1)은 50% 넘게 샌다.
- 굽는 중 저장 → 복원 → 계속 실행이 비트 동일하다."""
import numpy as np
from origo.experiments import exp05
from origo.experiments.exp01 import step
from origo.s_solids.clay import poly_area
from origo.w_world.world import World


def test_exp05_shape_dry_fire_and_hold_water():
    sc = exp05.build(); rec = {}; w = sc['world']
    st0 = dict(w.clay.p[sc['lump']]); water0 = w.ledger[('water', sc['lump'])]; vap0 = w.ledger[w.air.account('vapor')]
    step(sc, exp05.press(sc, rec))
    o = exp05.pot(w); st = w.clay.p[o]
    assert rec['pestle_held'] and rec['depth'] > 0.035, rec
    assert o in w.water.containers.c
    V = poly_area(st['R']) * st['H'] - poly_area(st['rc']) * st['d']
    assert abs(V / st0['V'] - 1) <= 0.01, (V, st0['V'])
    w.ledger.check_closed()
    step(sc, exp05.put_down(sc)); step(sc, exp05.carry_to_fire(sc, rec))
    assert rec['picked'] and rec['on_fire'], rec
    step(sc, exp05.fire_pot(sc, rec))
    o = exp05.pot(w); R, _ = w.body_frame(o)
    assert rec['ignite_s'] is not None and R[2, 2] > 0.95                   # 똑바로 선 채 구웠다
    assert rec['clay_water'] < 0.01 * water0 and w.ledger[w.air.account('vapor')] - vap0 >= 0.99 * water0
    assert rec['s'] >= 0.9 and rec['material'] == 'fired_clay', rec
    from origo.m_matter import materials
    assert np.allclose(w.fire.colors[o], materials.get('fired_clay')['color'], atol=0.02)
    assert exp05.hold_test(w, o) > 0.95
    w.ledger.check_closed(); w.water.check(); w.air.check()


def small_fire_world():
    w = World(seed=0, threads=2, air=dict(half=16.0, height=8.0))
    w.add_object('granite', 'box', [0.3, 0.3, 0.02], [0, 0, 0.02], static=True)
    fuel, top = exp05.hearth(w, np.zeros(2), th=0.02, side=False, z0=0.04)
    o = w.clay.add([0, 0, top + 0.0005], d=0.04)
    for _ in range(50): w.control_tick()
    return w, fuel, o


def test_underfired_pot_leaks_and_restore_mid_firing():
    w, fuel, o = small_fire_world()
    assert exp05.ignite(w, fuel[:2]) is not None
    for _ in range(500): w.control_tick()
    blob = w.save()
    for _ in range(100): w.control_tick()
    a = w.state_hash(); w2 = World.restore(blob, 2)
    for _ in range(100): w2.control_tick()
    assert w2.state_hash() == a
    for _ in range(1200 * 100):
        w.control_tick()
        if w.clock.tick % 500 == 0 and not any(exp05.burning(w, f) for f in fuel): break
    for _ in range(3000): w.control_tick()
    o = exp05.pot(w); assert w.clay.p[o]['s'] < 0.1 and w.objects[o]['material'] == 'clay'
    assert exp05.hold_test(w, o) < 0.5
    w.ledger.check_closed(); w.water.check()


def test_only_wet_clay_yields():
    def pressed(water_frac=0.18, fired=False, F=100.0):
        w = World(seed=0, threads=2)
        w.add_object('granite', 'box', [0.2, 0.2, 0.02], [0, 0, 0.02], static=True)
        o = w.clay.add([0, 0, 0.0405], water_frac=water_frac)
        if fired: w.clay.p[o]['s'] = 1.0; w.clay.heat_tick(0.1)
        b = w.add_object('granite', 'box', [0.01, 0.01, 0.02], [0, 0, 0.0405 + 0.07 + 0.0205], sleep_allowed=False); bb = w.objects[b]['body']
        for _ in range(100):
            X = w.core.poses64(np.array([bb], np.uint32))[0]; w.core.push(bb, np.array([0, 0, -F], np.float32), X[:3]); w.control_tick()
        w.ledger.check_closed(); return w.clay.p[exp05.pot(w)]['d']
    assert pressed() > 0
    assert pressed(water_frac=0.05) == 0.0 and pressed(fired=True) == 0.0
