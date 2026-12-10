"""언 그릇과 언 못의 판(M04 얼음, A91). 기준은 돌리기 전에 적었다(P 위치 1 cm, 해석해 1%, 장부 A):
- 그릇 물이 언다: 네모 그릇(속 28 × 28 cm) 물 5 L가 −10 °C 공기에서 5분 동안 언 얼음 = 지표수와 같은 Stefan 해석해(A = 수면 넓이) ±1%.
  반쯤 언 그릇은 구멍(4 cm²)으로 60초 동안 물만 새고 얼음은 남는다(남은 계정 = 얼음 ±1e-9). 다 언 그릇은 새지 않는다(10초 뒤 100%). 장부 닫힘.
- 언 못에 판이 생긴다: 바닥 −0.5 m, 물 0.3 m 못을 얼음 5 cm로 얼리면(견딤 6.87e5 · 0.05² = 1.7 kN) 화강암 상자(20 cm, 약 21 kg, 약 210 N)가
  얼음 윗면(바닥 + 물 + 두께)에 1 cm 안으로 얹힌다. 지표수 바닥 배열(surf.z)과 World.H는 그대로다(비트 같음). 장부·물 배열 닫힘.
- 얇은 얼음은 깨진다: 같은 못 얼음 1 cm(견딤 68.7 N)에 같은 상자를 놓으면 그 칸이 깨지고 상자는 물속으로 가라앉아 바닥 2 cm 안에 닿는다.
- 개체가 얼음 위를 걷는다: 둑에서 5 cm 얼음 위로 걸어가면 몸통이 얼음 윗면 + 0.9 m에서 1 cm 안이다(60 kg = 589 N < 1.7 kN). 2 cm 얼음(275 N)은 깨져
  몸통이 못 바닥 + 0.9 m로 내려간다.
- 저장 → 복원 → 계속이 비트 동일하다(판·깨진 칸 포함)."""
import numpy as np
from origo.w_world.world import World
from origo.w_world import terrain
from origo.experiments.common import box_bowl
from origo.i_interface.puppet import Puppet, run as prun
from origo.f_fluids.ice import A_GOLD
from origo.t_thermal.phase import L_F, K_ICE
from test_f01_f02_water import run

BED, LEVEL, R = -0.5, -0.2, 3.0


def pond_world():
    xs = np.linspace(-terrain.HALF, terrain.HALF, terrain.N); X, Y = np.meshgrid(xs, xs)
    H = np.where((np.abs(X) < R) & (np.abs(Y) < R), BED, 0.0)
    w = World(seed=0, threads=2, heights=H); w.water.fill(LEVEL, mask=w.water.surf.z < LEVEL - 1e-6); return w


def freeze_to(w, d):
    """못 칸마다 물에서 얼음 d m 몫을 옮긴다(같은 계정, 질량 그대로) 뒤 판을 다시 만든다. 공기도 −10 °C로 둬서 녹지 않게."""
    s = w.water.surf; A = s.cell ** 2; J, I = np.nonzero(s.h > 0)
    dm = np.minimum(s.h[J, I] * 1000.0 * A, d * 917.0 * A); s.h[J, I] -= dm / (1000.0 * A); s.ice[J, I] += dm
    s.ice_kg = float(s.ice.sum()); s.reset_box(); s.reconcile()
    air = w.air; air.T[:] += 263.15 - air.T_bg; air.T_bg = air.T_out = 263.15
    w.ice.update(force=True)


def top(w, x=0.0, y=0.0):
    s = w.water.surf; j, i = s.ij(x, y); return s.z[j, i] + s.h[j, i] + s.ice[j, i] / (917.0 * s.cell ** 2)


def closed(w):
    w.ledger.check_closed(); w.water.check(); w.air.check()


def test_bowl_water_freezes_and_ice_does_not_leak():
    from origo.t_thermal.heat import H_CONV, SIGMA
    a = 0.28
    w = World(seed=0, threads=2); parts, cav = box_bowl(a, 0.14, 0.01)
    o = w.add_object('wood', 'compound', parts, [0, 0, 0.01], sleep_allowed=False); w.water.containers.add(o, cav, [(np.array([0, 0, 0.01]), 4e-4)])
    c = w.water.containers; c.c[o]['holes'] = []                                   # 구멍은 얼린 뒤에 연다
    run(w, 0.3); c.pour_in(o, 5.0, ('external', 'world')); run(w, 0.5)
    air = w.air; air.T[:] += 263.15 - air.T_bg; air.T_bg = air.T_out = 263.15
    for _ in range(600): w.phase._freeze_containers(0.5)
    A = a * a; h = H_CONV + 4 * 0.97 * SIGMA * ((263.15 + 273.15) / 2) ** 3
    qa, qb, qc = 1 / (2 * 917.0 * A * K_ICE), 1 / (h * A), -10.0 * 300.0 / L_F
    expect = (-qb + np.sqrt(qb * qb - 4 * qa * qc)) / (2 * qa)
    assert abs(c.c[o]['ice'] / expect - 1) <= 0.01, (c.c[o]['ice'], expect)
    ice = c.c[o]['ice']; c.c[o]['holes'] = [(np.array([0, 0, 0.01]), 4e-4)]
    for _ in range(6000): w.control_tick()                                          # 반쯤 언 그릇: 물만 샌다(Torricelli 약 37 s, 공기 −10 °C라 조금 더 언다)
    assert abs(w.ledger[c.account(o)] - c.c[o]['ice']) <= 1e-9 and c.c[o]['ice'] >= ice
    closed(w)
    c.pour_in(o, 1.0, ('external', 'world')); c.c[o]['ice'] = w.ledger[c.account(o)]  # 다 언 그릇
    m = w.ledger[c.account(o)]
    for _ in range(1000): w.control_tick()
    assert w.ledger[c.account(o)] == m
    closed(w)


def test_pond_ice_holds_a_stone_and_keeps_the_bed():
    w = pond_world(); z0 = w.water.surf.z.copy(); H0 = w.H.copy()
    freeze_to(w, 0.05)
    o = w.add_object('granite', 'box', [0.1] * 3, [0.2, 0.3, top(w) + 0.12]); run(w, 2.0)
    V, _ = w.mesh_world(o)
    assert abs(V[:, 2].min() - top(w, 0.2, 0.3)) <= 0.01, (V[:, 2].min(), top(w, 0.2, 0.3))
    assert np.array_equal(w.water.surf.z, z0) and np.array_equal(w.H, H0) and not w.ice.broken
    closed(w)
    blob = w.save(); run(w, 0.5); a = w.state_hash(); w2 = World.restore(blob, 2); run(w2, 0.5); assert w2.state_hash() == a


def test_thin_pond_ice_breaks_under_a_stone():
    w = pond_world(); freeze_to(w, 0.01)
    o = w.add_object('granite', 'box', [0.1] * 3, [0.2, 0.3, top(w) + 0.11])
    assert w.ledger[('object', o)] * 9.81 > A_GOLD * 0.01 ** 2
    run(w, 4.0); V, _ = w.mesh_world(o)
    assert w.ice.broken and abs(V[:, 2].min() - BED) <= 0.02, (w.ice.broken, V[:, 2].min())
    closed(w)


def test_agent_walks_onto_thick_ice_and_breaks_thin_ice():
    for d, holds in ((0.05, True), (0.02, False)):
        w = pond_world(); freeze_to(w, d)
        k = w.add_agent(-5.0, 0.3, 0.0); p = Puppet(w, k)
        for _ in range(200): w.control_tick(np.stack([p.apply()]))
        prun(w, [p], p.walk_to(0.0, 0.3, 0.0, vmax=1.0, tol=0.05)); prun(w, [p], p.wait(1.0))
        c = p.torso()[0]
        want = (top(w, c[0], c[1]) if holds else BED) + 0.9
        assert abs(c[2] - want) <= 0.01, (d, c[2], want, w.ice.broken)
        assert bool(w.ice.broken) != holds
        closed(w)
