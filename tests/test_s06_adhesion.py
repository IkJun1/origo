"""S06 접착·합치기(A95). 기준은 돌리기 전에 적었다(힘 15% = P 표 질량·힘, 장부 A, 재현 비트 동일):
- 송진: 90 °C로 데운 송진 덩이(2 cm)를 자루(고정) 위에 두고 부싯돌 조각을 40 N으로 1초 누른 뒤 식히면(판 온도 27 °C) 송진–조각, 송진–자루 이음이 생긴다.
  이음 넓이 = min(40 N / 10 kPa, 송진 부피^(2/3)) → 세기 = 1 MPa × 넓이. 조각을 세기의 0.8배로 끌어도 1 mm 넘게 움직이지 않고, 1.2배면 떨어진다(1 cm 넘게).
- 찬 송진(20 °C)은 같은 힘으로 눌러도 붙지 않는다. 붙은 송진을 다시 90 °C로 데우면 이음이 풀려 조각을 5 N으로 들 수 있다.
- 점토: 물 18%의 젖은 점토 덩이 둘을 60 N으로 누르고 놓으면 0.1초 뒤 이어진다(넓이 = min(60 N / 20 kPa, 부피^(2/3)), 세기 = 20 kPa × 넓이).
  위 덩이를 세기의 0.8배로 들어도 붙어 있고 1.2배면 떨어진다. 물 5% 덩이끼리, 젖은 점토와 화강암은 붙지 않는다.
  마르면(물 6%) 세기 = min(항복 응력, 2 MPa) × 넓이, 구우면 10 MPa × 넓이(1%).
- 이음이 있는 세계의 저장 → 복원 → 계속이 비트 동일하다. 장부 닫힘."""
import numpy as np
from origo.w_world.world import World
from origo.s_solids.clay import poly_area

TOP = 0.04


def push(w, o, F, ticks):
    b = w.objects[o]['body']
    for _ in range(ticks):
        X = w.core.poses64(np.array([b], np.uint32))[0]; w.core.push(b, np.asarray(F, np.float32), X[:3]); w.control_tick()


def pos(w, o): return w.core.poses64(np.array([w.objects[o]['body']], np.uint32))[0][:3].copy()


def resin_scene(T=363.15):
    w = World(seed=0, threads=2)
    w.add_object('granite', 'box', [0.3, 0.3, 0.02], [0, 0, 0.02], static=True)
    haft = w.add_object('wood', 'box', [0.10, 0.015, 0.015], [0, 0, TOP + 0.015], static=True)
    resin = w.add_object('resin', 'box', [0.01] * 3, [0.05, 0, TOP + 0.03 + 0.0101])
    w.heat.get(resin).T[:] = T
    flake = w.add_object('flint', 'box', [0.02, 0.01, 0.003], [0.05, 0, TOP + 0.05 + 0.0032])
    for _ in range(20): w.control_tick()
    return w, haft, resin, flake


def strength(w, resin):
    V = w.ledger[('object', resin)] / 1070.0; return 1e6 * min(40.0 / 1e4, V ** (2 / 3))


def test_resin_sets_when_it_cools_and_holds_to_its_strength():
    for k, ok in ((0.8, True), (1.2, False)):
        w, haft, resin, flake = resin_scene()
        push(w, flake, [0, 0, -40.0], 100); assert w.bonds.pend and not w.bonds.joints
        w.heat.get(resin).T[:] = 300.15; w.control_tick()
        assert len(w.bonds.joints) == 2, w.bonds.log
        F = strength(w, resin); assert all(abs(j['F'] / F - 1) <= 1e-9 for j in w.bonds.joints.values()), ([j['F'] for j in w.bonds.joints.values()], F)
        x0 = pos(w, flake); push(w, flake, [0, 0, k * F], 20); d = np.linalg.norm(pos(w, flake) - x0)
        assert (d <= 1e-3) if ok else (d > 0.01), (k, d, w.bonds.log)
        w.ledger.check_closed()
        if ok:
            blob = w.save(); push(w, flake, [0, 0, 0.5 * F], 20); a = w.state_hash()
            w2 = World.restore(blob, 2); push(w2, flake, [0, 0, 0.5 * F], 20); assert w2.state_hash() == a


def test_cold_resin_does_not_stick_and_reheated_resin_lets_go():
    w, haft, resin, flake = resin_scene(T=293.15)
    push(w, flake, [0, 0, -40.0], 100); w.control_tick(); assert not w.bonds.pend and not w.bonds.joints
    w, haft, resin, flake = resin_scene()
    push(w, flake, [0, 0, -40.0], 100); w.heat.get(resin).T[:] = 300.15; w.control_tick(); assert len(w.bonds.joints) == 2
    w.heat.get(resin).T[:] = 363.15; w.control_tick(); assert not w.bonds.joints
    x0 = pos(w, flake); push(w, flake, [0, 0, 5.0], 30); assert pos(w, flake)[2] - x0[2] > 0.01
    w.ledger.check_closed()


def clay_pair(water=0.18, top_mat=None):
    w = World(seed=0, threads=2)
    w.add_object('granite', 'box', [0.3, 0.3, 0.02], [0, 0, 0.02], static=True)
    lo = w.clay.add([0, 0, TOP + 0.0005], R=0.03, H=0.04, water_frac=water)
    hi = w.clay.add([0, 0, TOP + 0.041], R=0.03, H=0.04, water_frac=water) if top_mat is None else w.add_object(top_mat, 'box', [0.03, 0.03, 0.02], [0, 0, TOP + 0.061])
    for _ in range(20): w.control_tick()
    return w, lo, hi


def clay_A(w, o):
    V = w.ledger[("object", o)] / 1900.0; return min(60.0 / 2e4, V ** (2 / 3))          # 넓이 상한 = 질량 / 밀도의 2/3제곱(모델 정의)


def test_wet_clay_lumps_join_and_hold_to_their_strength():
    for k, ok in ((0.8, True), (1.2, False)):
        w, lo, hi = clay_pair()
        push(w, hi, [0, 0, -60.0], 50); push(w, hi, [0, 0, 0.0], 15); assert len(w.bonds.joints) == 1, w.bonds.log
        j = next(iter(w.bonds.joints.values())); A = clay_A(w, lo)
        assert abs(j['A'] / A - 1) <= 1e-9 and abs(j['F'] / (2e4 * A) - 1) <= 1e-9, (j['A'], A, j['F'])
        b = w.objects[lo]['body']; x0 = pos(w, hi)
        for _ in range(20):
            X = w.core.poses64(np.array([b], np.uint32))[0]; w.core.push(b, np.array([0, 0, -60.0], np.float32), X[:3])
            Y = w.core.poses64(np.array([w.objects[hi]['body']], np.uint32))[0]; w.core.push(w.objects[hi]['body'], np.array([0, 0, k * j['F']], np.float32), Y[:3]); w.control_tick()
        d = np.linalg.norm(pos(w, hi) - x0)
        assert (d <= 1e-3) if ok else (d > 0.01), (k, d)
        w.ledger.check_closed()


def test_dry_clay_and_clay_on_stone_do_not_join():
    w, lo, hi = clay_pair(water=0.05); push(w, hi, [0, 0, -60.0], 50); push(w, hi, [0, 0, 0.0], 15); assert not w.bonds.joints
    w, lo, hi = clay_pair(top_mat='granite'); push(w, hi, [0, 0, -60.0], 50); push(w, hi, [0, 0, 0.0], 15); assert not w.bonds.joints


def test_clay_joint_strengthens_when_dry_and_fired():
    w, lo, hi = clay_pair(); push(w, hi, [0, 0, -60.0], 50); push(w, hi, [0, 0, 0.0], 15); A = clay_A(w, lo)
    for o in (lo, hi):
        L = w.ledger; m = L[('object', o)]; L.transfer(('water', o), ('external', 'world'), L[('water', o)] - 0.06 * m)
    w.bonds.heat_tick(); j = next(iter(w.bonds.joints.values()))
    want = min(w.clay.yield_stress(lo), 2e6) * A; assert abs(j['F'] / want - 1) <= 0.01, (j['F'], want)
    for o in (lo, hi): w.clay.p[o]['s'] = 1.0
    w.clay.heat_tick(0.1); w.bonds.heat_tick(); j = next(iter(w.bonds.joints.values()))
    assert abs(j['F'] / (1e7 * A) - 1) <= 0.01, j['F']
    w.ledger.check_closed()
