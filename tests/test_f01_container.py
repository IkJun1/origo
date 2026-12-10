"""F01 용기 속 물(부피 모델)과 F02 용기 수위. 기준은 돌리기 전에 적었다(P 위치·시각 10%, 질량·힘 15%, 장부 A):
- 수위: 네모 그릇(속 28 × 28 × 14 cm)에 5 L를 부으면 수면 높이 = 5 L / 속 바닥 넓이 ±10%, 그릇 몸체 질량 = 그릇 + 물 ±1%.
- 기울이면 쏟아진다: 20° 쐐기 위 그릇에 8 L를 부으면 남는 물 = 기운 그릇의 들이(a²(H − a tanθ / 2)) ±10%. 넘친 물은 아래 그릇이 받고
  (붓기), 받는 그릇이 없으면 지표수로 간다. 장부 닫힘.
- 구멍으로 샌다: 바닥 구멍 4 cm²로 물이 1%까지 빠지는 시간 = (A_속 / (C_d A_구멍)) (√(2 h₀ / g) − √(2 · 0.01 h₀ / g)) ±10%(Torricelli).
  (처음에는 '다 빠지는 시간'이었다. 그릇이 지형에 8 mm 가라앉아 평평했던 동안만 맞았다. A81로 바로 선 그릇은 D 허용 안에서 0.1° 기울어 가운데 구멍 밑에 4.9 mL가 남는다.)
- 잠긴 부피만큼 수위가 오른다: 화강암 6 cm 정육면체를 넣으면 수위가 V / A_속 ±10% 오른다. 나무 토막은 그릇 물에 뜬다(잠긴 깊이 = 두께 × 밀도비 ±15%).
- 잠기면 찬다: 웅덩이 바닥에 가라앉은 화강암 그릇이 입구 높이까지 찬다(들이 ±10%).
- 저장 → 복원 → 계속 실행이 비트 동일."""
import numpy as np
from origo.w_world.world import World
from origo.experiments.common import box_bowl
from origo.f_fluids.container import RHO, CD
from origo.m_matter import materials
from test_f01_f02_water import basin_world, run

A_IN, H_IN, T = 0.28, 0.14, 0.01


def bowl(w, pos, q=(1, 0, 0, 0), material='wood', holes=()):
    parts, cav = box_bowl(A_IN, H_IN, T); o = w.add_object(material, 'compound', parts, pos, q=q, sleep_allowed=False)
    w.water.containers.add(o, cav, holes); return o


def fill(w, o, litres):
    w.water.containers.pour_in(o, litres, ('external', 'world'))


def level(w, o):
    c = w.water.containers.c[o]; R, x = w.body_frame(o); return c['L'] - (x[2] + (R @ [0, 0, T])[2])


def closed(w):
    w.ledger.check_closed(); w.water.check(); w.air.check()


def test_container_level_and_mass():
    w = World(seed=0, threads=2); o = bowl(w, [0, 0, 0.01]); run(w, 0.3); fill(w, o, 5.0); run(w, 0.5)
    assert abs(level(w, o) / (5e-3 / A_IN ** 2) - 1) <= 0.10, level(w, o)
    m = w.core.spec(w.objects[o]['body'])['mass']; assert abs(m / (w.ledger[('object', o)] + 5.0) - 1) <= 0.01
    M = w.water.mesh(force=True).reshape(-1, 3, 3); L = w.water.containers.c[o]['L']               # 보이는 것: 수면 다각형이 수위에 그려진다
    assert len(M) >= 2 and np.abs(M[:, :, 2] - L).max() < 1e-6
    closed(w)


def tilted(th):
    return [np.cos(th / 2), 0, np.sin(th / 2), 0]


def test_container_tilt_spills_into_bowl_below_or_ground():
    th = np.radians(20)
    for catch in (True, False):
        w = World(seed=0, threads=2)
        wedge = w.add_object('granite', 'box', [0.3, 0.3, 0.05], [0, 0, 0.30], q=tilted(th), static=True)
        R = np.array([[np.cos(th), 0, np.sin(th)], [0, 1, 0], [-np.sin(th), 0, np.cos(th)]])    # y축 둘레 θ: +x 쪽이 낮다
        o = bowl(w, np.array([0, 0, 0.30]) + R @ [0.15, 0, 0.0505], q=tilted(th), material='granite')   # 쐐기 낮은 끝 쪽: 주둥이가 쐐기 밖으로
        low = None
        if catch: low = bowl(w, [0.45, 0, 0.0])
        w.water.soil.pet = 0.0                                                 # 증발을 끈다(흙 전체의 증발이 공기 경계로 나가 셈을 흐린다)
        run(w, 0.5); soil0 = w.water.soil.mass(); vap0 = w.ledger[('air', 'vapor')]; fill(w, o, 8.0); run(w, 1.0)
        keep = A_IN ** 2 * (H_IN - A_IN * np.tan(th) / 2)
        assert abs(w.water.containers.volume(o) / keep - 1) <= 0.10, (w.water.containers.volume(o), keep)
        spilled = 8e-3 - w.water.containers.volume(o)
        if catch: assert abs(w.water.containers.volume(low) / spilled - 1) <= 0.01, (w.water.containers.volume(low), spilled)
        else:                                                             # 땅으로: 지표수 + 흙에 스민 물 + 증발 = 쏟아진 물
            got = w.water.surf.mass() + w.water.soil.mass() - soil0 + w.ledger[('air', 'vapor')] - vap0
            assert abs(got / (spilled * RHO) - 1) <= 0.01, (got, spilled * RHO)
        closed(w)


def test_container_hole_drains_like_torricelli():
    A_h = 4e-4; w = World(seed=0, threads=2); o = bowl(w, [0, 0, 0.01], holes=[([0.0, 0.0, T], A_h)])
    run(w, 0.3); fill(w, o, 5.0); w.water.containers.step(0.0); h0 = level(w, o); t = 0.0
    v0 = w.water.containers.volume(o)
    while w.water.containers.volume(o) > 0.01 * v0 and t < 200: run(w, 0.04); t += 0.04   # 1%까지(A81: D 정지 관통 1 mm 안의 기울기가 가운데 구멍 밑에 물을 남길 수 있다, 이 그릇은 최대 약 32 mL)
    ana = A_IN ** 2 / (CD * A_h) * (np.sqrt(2 * h0 / 9.81) - np.sqrt(2 * 0.01 * h0 / 9.81))   # Torricelli: 수위 h0 → 0.01 h0까지
    assert abs(t / ana - 1) <= 0.10, (t, ana)
    closed(w)


def test_container_level_rises_by_submerged_volume_and_wood_floats():
    w = World(seed=0, threads=2); o = bowl(w, [0, 0, 0.01]); run(w, 0.3); fill(w, o, 5.0); run(w, 0.5); L0 = level(w, o)
    st = w.add_object('granite', 'box', [0.03, 0.03, 0.03], [0, 0, 0.09], sleep_allowed=False); run(w, 1.5)
    assert abs((level(w, o) - L0) / (0.06 ** 3 / A_IN ** 2) - 1) <= 0.10, (level(w, o) - L0)
    wood = w.add_object('wood', 'box', [0.04, 0.04, 0.02], [0.08, 0.08, 0.12], sleep_allowed=False); run(w, 3.0)
    z = w.core.poses64(np.array([w.objects[wood]['body']], np.uint32))[0, 2]
    draft = w.water.containers.c[o]['L'] - (z - 0.02); expect = 0.04 * materials.get('wood')['density'] / RHO
    assert abs(draft / expect - 1) <= 0.15, (draft, expect)
    closed(w)


def test_container_fills_when_submerged():
    w = basin_world(-0.2, depth=1.0, R=6.0); o = bowl(w, [0, 0, -0.99], material='granite'); run(w, 6.0)
    cap = A_IN ** 2 * H_IN
    assert abs(w.water.containers.volume(o) / cap - 1) <= 0.10, w.water.containers.volume(o)
    closed(w)


def test_container_snapshot_restore_bit_identical():
    A_h = 4e-4; w = World(seed=0, threads=2); o = bowl(w, [0, 0, 0.01], holes=[([0.0, 0.0, T], A_h)]); fill(w, o, 3.0)
    run(w, 0.5); blob = w.save(); run(w, 1.0); a = (w.state_hash(), w.water.containers.volume(o))
    w2 = World.restore(blob, 2); run(w2, 1.0); assert (w2.state_hash(), w2.water.containers.volume(o)) == a
