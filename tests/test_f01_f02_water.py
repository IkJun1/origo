"""F01 지표수와 F02 부력·항력(REQUIREMENTS 3.2). 기준은 돌리기 전에 적었다(댐 붕괴 문턱은 A53):
- F01 잔잔한 호수: 굴곡진 바닥(일부는 물 위로 나옴)의 잔잔한 물이 20초 동안 그대로다(속도 ≤ 1e-9 m/s, 수면 변화 ≤ 1e-9 m. D 정지 물체).
- F01 댐 붕괴(B, P 위치·시각 10%): 마른 바닥, 처음 수심 1 m, 운용 해상도 1 m 칸. 수심 5 cm 앞머리가 10·20·40 m에 닿는 시각이 Ritter 해의 10% 안.
- F01 물 부피(A): 샘에서 들어와 경사로 흘러 열린 경계로 나가는 동안 장부가 닫히고(1e-9) 배열 합 = 장부 계정, 음수 수심 없음.
- F02 뜨고 가라앉음: 웅덩이에 떨군 나무 상자는 떠서 잠긴 깊이 = 두께 × 나무/물 밀도 ±15%(P 질량·힘), 화강암 상자는 바닥에 가라앉는다.
- F02 부력 크기(P 15%): 물속 바닥에 놓인 화강암이 바닥을 미는 힘 = (질량 − 물 밀도 × 부피) × g ±15%.
- F02 D: 뜬 상자의 역학 에너지(위치 + 운동 + 잠긴 부피의 부력 위치 에너지)가 0.5초 뒤부터 늘지 않는다(0.1%/s 안).
- 저장 → 복원 → 계속 실행이 비트 동일(A)."""
import numpy as np
import pytest
from origo.f_fluids.water import SurfaceWater, G, RHO
from origo.m_matter.ledger import Ledger
from origo.m_matter import materials
from origo.w_world.world import World
from origo.w_world import terrain


def ledger():
    led = Ledger(); led.open(('external', 'world'), 0.0); return led


def test_f01_lake_at_rest_stays_still():
    n = 40; x = np.arange(n); X, Y = np.meshgrid(x, x); z = 0.4 * np.sin(X / 3.0) * np.cos(Y / 4.0)
    led = ledger(); s = SurfaceWater(led, z, 1.0, (0, 0)); s.h[:] = np.maximum(0.1 - z, 0.0)
    s.reset_box(); led.transfer(("external", "world"), s.ACCOUNT, s.mass()); eta0 = (s.z + s.h)[s.h > 0].copy()
    assert (s.h == 0).any() and (s.h > 0).any()           # 물 위로 나온 바닥이 있다(젖음·마름 경계)
    for _ in range(500): s.step(0.04)
    wet = s.h > 0
    assert np.abs(s.hu).max() <= 1e-9 and np.abs(s.hv).max() <= 1e-9
    assert np.abs((s.z + s.h)[wet] - eta0).max() <= 1e-9


def test_f01_dam_break_arrival_matches_ritter():
    cell, nx, th = 1.0, 240, 0.05
    led = ledger(); s = SurfaceWater(led, np.zeros((3, nx)), cell, (-120.0, -1.5), manning=0.0)
    x = s.o[0] + (np.arange(nx) + 0.5) * cell; s.h[:, x < 0] = 1.0; s.reset_box(); led.transfer(('external', 'world'), s.ACCOUNT, s.mass())
    xs = (10.0, 20.0, 40.0); arr = {}; t = 0.0; prev = s.h[1].copy()
    while t < 15 and len(arr) < len(xs):
        s.step(0.04); t += 0.04
        for X in xs:
            i = int((X - s.o[0]) / cell)
            if X not in arr and s.h[1, i] > th: arr[X] = t - 0.04 + 0.04 * (th - prev[i]) / (s.h[1, i] - prev[i])
        prev = s.h[1].copy()
    for X in xs:
        ritter = X / (2 * np.sqrt(G * 1.0) - 3 * np.sqrt(G * th))
        assert abs(arr[X] / ritter - 1) <= 0.10, (X, arr[X], ritter)
    assert abs(led[s.ACCOUNT] - s.mass()) <= 1e-9 * led[s.ACCOUNT]


def test_f01_spring_flows_out_with_closed_ledger():
    nx, ny = 50, 12; x = np.arange(nx); y = np.arange(ny)
    z = 0.05 * (nx - x)[None, :] + 0.3 * np.abs(y - 5.5)[:, None] / 6                 # 기울기 5%의 V자 수로, +x 끝이 열린 경계
    led = ledger(); s = SurfaceWater(led, z, 1.0, (0, 0)); out = 0.0; q, T = 50.0, 300.0; late = 0.0
    for k in range(int(T / 0.04)):                           # 샘 50 kg/s, 5분
        s.add(2.5, 6.0, q * 0.04, ('external', 'world')); s.step(0.04); out += s.outflow
        if k * 0.04 >= T - 30: late += s.outflow
        assert s.h.min() >= 0
    assert late >= 0.9 * q * 30                              # 정상 상태: 나가는 양 ≈ 들어오는 양(쌓이지 않음)
    assert abs(led[s.ACCOUNT] - s.mass()) <= 1e-9 * max(led[s.ACCOUNT], 1.0)
    assert abs(led[s.ACCOUNT] + out - q * T) <= 1e-9 * q * T     # 들어온 물 = 남은 물 + 나간 물
    assert abs(led.total()) <= 1e-9 * q * T                  # 장부 닫힘(바깥 계정이 들어온 만큼 음수, 나간 만큼 다시 양수)


def basin_world(level=-0.2, depth=1.0, R=4.0):
    xs = np.linspace(-terrain.HALF, terrain.HALF, terrain.N); X, Y = np.meshgrid(xs, xs)
    H = np.minimum(0.0, -depth + (np.hypot(X, Y) / R) ** 2 * depth)
    w = World(seed=0, threads=4, heights=H)
    w.water.fill(level, mask=w.water.surf.z < level); return w


def run(w, s):
    for _ in range(int(round(s / 0.01))): w.control_tick()


def test_f02_wood_floats_granite_sinks():
    level = -0.2; w = basin_world(level)
    wood = w.add_object('wood', 'box', [0.3, 0.3, 0.1], [0.5, 0.0, level + 0.3])
    stone = w.add_object('granite', 'box', [0.1, 0.1, 0.1], [-1.0, 0.0, level + 0.3])
    run(w, 10.0)
    P = w.core.poses64(np.array([w.objects[wood]['body'], w.objects[stone]['body']], np.uint32))
    draft = level - (P[0, 2] - 0.1); expect = 0.2 * materials.get('wood')['density'] / RHO
    assert abs(draft / expect - 1) <= 0.15, (draft, expect)
    floor = w.water.surf.z[w.water.surf.ij(P[1, 0], P[1, 1])]
    assert P[1, 2] - 0.1 < floor + 0.1 and P[1, 2] < level - 0.3            # 바닥에 가라앉았다(바닥 표본 근사 ±10 cm)
    w.ledger.check_closed(); w.water.check()


def test_f02_buoyancy_reduces_contact_force():
    level = -0.2; w = basin_world(level, depth=1.0, R=6.0)
    stone = w.add_object('granite', 'box', [0.1, 0.1, 0.1], [0.0, 0.0, -0.85], sleep_allowed=False); b = w.objects[stone]['body']   # 잠들면 접촉 요약이 없다
    run(w, 3.0)
    F = []
    for _ in range(50):
        w.control_tick(); P = np.concatenate(w.events['pairs']) if w.events['pairs'] else np.zeros((0, 18))
        F.append(sum(r[2] for r in P if b in (int(r[0]), int(r[1]))) / 0.01)
    m = w.ledger[('object', stone)]; V = 0.2 ** 3
    expect = (m - RHO * V) * 9.81
    assert w.core.poses64(np.array([b], np.uint32))[0, 2] + 0.1 < level            # 잠겨 있다
    assert abs(np.mean(F) / expect - 1) <= 0.15, (np.mean(F), expect, m * 9.81)


def test_f02_floating_box_energy_does_not_grow():
    level = -0.2; w = basin_world(level)
    wood = w.add_object('wood', 'box', [0.3, 0.3, 0.1], [0.5, 0.0, level + 0.15]); b = w.objects[wood]['body']
    m = w.ledger[('object', wood)]; A = 0.36
    def energy():                                                                  # 위치 + 운동 + 부력 위치 에너지 ρgA d²/2(평평히 뜬 상자, 잠긴 깊이 d)
        x = w.core.poses64(np.array([b], np.uint32))[0]; z = x[2]; v = x[7:10]
        d = np.clip(level - (z - 0.1), 0, 0.2)
        return m * 9.81 * z + 0.5 * m * v @ v + RHO * 9.81 * A * d * d / 2
    run(w, 0.5); E = []
    for _ in range(300): w.control_tick(); E.append(energy())
    E = np.array(E); scale = m * 9.81 * 0.2                                       # 계 에너지 규모: 두께만큼 떨어지는 위치 에너지
    assert np.max(E[1:] - np.minimum.accumulate(E)[:-1]) <= 1e-3 * scale * 3.0, np.max(E[1:] - np.minimum.accumulate(E)[:-1])


def test_water_snapshot_restore_bit_identical():
    level = -0.2; w = basin_world(level)
    w.add_object('wood', 'box', [0.3, 0.3, 0.1], [0.5, 0.0, level + 0.3]); w.water.add_spring(2.0, 0.0, 5.0)
    run(w, 1.0); blob = w.save(); run(w, 1.0); a = (w.state_hash(), w.water.surf.h.tobytes())
    w2 = World.restore(blob, 4); run(w2, 1.0); b = (w2.state_hash(), w2.water.surf.h.tobytes())
    assert a == b


def test_water_is_visible_to_agent_eyes():
    """보이는 것: 개체 눈에 웅덩이 수면이 보이고(물 색), 물이 빠지면 사라진다(O01)."""
    from origo.w_world.runner import Runner
    w = basin_world(-0.2, depth=1.0, R=6.0); w.add_agent(-6.5, 0.0, 0.0)          # 웅덩이 가장자리에서 +x(웅덩이 쪽)를 본다
    run(w, 0.5)
    r = Runner(w, render=True, sound=False, b_procs=False, fake=None)
    def water_px():
        for _ in range(8): r.control_tick()
        r.run(0.0); img = r.bus.latest(0).astype(int)
        return int((img[..., 2] - img[..., 0] > 20).sum())            # 물: 파랑이 빨강보다 뚜렷이 크다(흙은 빨강 쪽, 하늘은 회색)
    try:
        full = water_px()
        s = w.water.surf; s.h[:] = 0; s.hu[:] = 0; s.hv[:] = 0; w.ledger.transfer(s.ACCOUNT, ('external', 'world'), w.ledger[s.ACCOUNT]); s.reset_box()
        for _ in range(4): r.control_tick()
        r.mesh_changed(); empty = water_px()
        assert full > 200 and empty < 0.1 * full, (full, empty)
    finally:
        r.close()
