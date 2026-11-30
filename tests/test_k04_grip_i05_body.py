"""K04·I05: 쥐기는 손이 닿거나 5 mm 안일 때만 생기고, 10 ms 창 평균 힘·토크가 상한을 넘으면 풀린다(3.5절).
구동기 힘 상한, 몸통 속도 상한, 순간이동 없음(7.2·7.3절)."""
import numpy as np
import pytest
from conftest import run
from wsim.w_world.world import World
from wsim.i_interface import scripted, body_spec as bs


def one_agent():
    w = World(seed=0, threads=2); w.add_agent(0, 0, 0); return w


def pose(w, b):
    return w.core.poses64(np.array([b], np.uint32))[0]


def hold_cmd(x=None, stiff=1.0, v=(0, 0, 0)):
    r = np.zeros((1, 31), np.float32); r[0, 0:3] = v; r[0, 3:6] = scripted.READY[0]; r[0, 6:9] = scripted.READY[1] if x is None else x
    r[0, 9:17] = [1, 0, 0, 0, 1, 0, 0, 0]; r[0, 23:25] = stiff; return r


@pytest.mark.parametrize('gap,expect', [(0.0, True), (0.003, True), (0.012, False)])
def test_grip_reach(gap, expect):
    w = one_agent(); hand = w.agents[0]['hand'][1]; p = pose(w, hand)
    o = w.add_object('granite', 'box', [0.03, 0.03, 0.03], p[:3] + [0, 0, -bs.HAND['half'][2] - 0.03 - gap], sleep_allowed=False)
    w.core.grip(0, 1)
    assert (w.core.gripped(0, 1) == w.objects[o]['body']) == expect


def test_grip_released_over_force_limit():
    """40 kg 돌(무게 392 N)은 유지 상한 300 N을 넘어 곧 풀린다. 0.5 kg는 유지된다."""
    for half, expect_held in ((0.155, False), (0.036, True)):           # 2650 kg/m3: 0.155 → 79 kg, 0.036 → 1 kg
        w = one_agent(); hand = w.agents[0]['hand'][1]; p = pose(w, hand)
        o = w.add_object('granite', 'box', [half] * 3, p[:3] + [0, 0, -bs.HAND['half'][2] - half - 0.001], sleep_allowed=False)
        w.core.grip(0, 1); assert w.core.gripped(0, 1) >= 0
        rel = []
        for _ in range(30):
            w.control_tick(hold_cmd(x=[0.0, -bs.SHOULDER['y'], -0.2]))
            rel += [r for e in w.events['release'] for r in e]
        assert (w.core.gripped(0, 1) >= 0) == expect_held
        if not expect_held: assert rel and rel[0][4] == 1                # 이유 1 = 상한 초과


def test_hand_force_cap_and_saturation():
    w = one_agent(); hand = w.agents[0]['hand'][1]
    w.control_tick(hold_cmd(x=[1.4, -0.3, 0.0]))                      # 닿지 않는 먼 목표: 힘이 상한에서 잘린다
    assert w.last_sat[0, 1] == 1
    for _ in range(20):
        w.control_tick(hold_cmd(x=[1.4, -0.3, 0.0]))
        F = w.core.hand_forces()[0, 1]; v = w.core.poses64(np.array([hand, w.agents[0]['torso']], np.uint32))[:, 7:10]
        assert np.linalg.norm(F) <= bs.DRIVE['Fmax'] * (1 + 1e-5)
        assert F @ (v[0] - v[1]) <= bs.DRIVE['Pmax'] * 1.2             # 일률 상한(스텝 시작 속도로 잘라서 끝 속도로는 조금 넘을 수 있다)


def test_torso_speed_limit_no_teleport():
    w = one_agent(); t = w.agents[0]['torso']; w.core.set_vmax(0, bs.WALK)
    prev = pose(w, t)[:3]; vmax = 0; jump = 0
    for c in range(200):
        w.control_tick(hold_cmd(v=(8.0, 0, 0)))                        # 상한보다 빠른 명령
        p = pose(w, t); vmax = max(vmax, np.hypot(*p[7:9])); jump = max(jump, np.linalg.norm(p[:3] - prev)); prev = p[:3]
    assert vmax <= bs.WALK * 1.02 and jump <= bs.WALK * 0.01 * 1.05
    assert abs(pose(w, t)[2] - (bs.TORSO['z'])) < 1e-3                # 넘어지지 않는다(몸통 높이·기울기 고정)


def test_speed_limit_function():
    assert bs.speed_limit(0.0, 0.0, run=False) == pytest.approx(bs.WALK)
    assert bs.speed_limit(0.0, 20.0, run=False) == pytest.approx(bs.WALK / 2)
    assert bs.speed_limit(0.3) < bs.speed_limit(0.0)


def test_scripted_swing_keeps_grip(small_world):
    run(small_world, 400)
    assert all(small_world.core.gripped(k, 1) >= 0 for k in range(2))


def test_m9_squat_reaches_ground_and_restores():
    """M9 쪼그리기(A69): 자세 명령으로 몸통이 0.75 m 내려가 손바닥이 땅의 돌(높이 4 cm)에 닿아 쥐고, 일어서면 몸통 캡슐이 처음 꼴로 돌아온다.
    쪼그린 동안 몸통 맨 아래가 땅 밑으로 가지 않는다. 쪼그린 채 저장 → 복원 → 계속이 비트 동일하다. 계약: 자세 2는 거부한다."""
    from wsim.i_interface.puppet import Puppet, run
    from wsim.i_interface import contract as C
    w = World(seed=0, threads=2); k = w.add_agent(0, 0, 0); p = Puppet(w, k)
    stone = w.add_object('granite', 'box', [0.03, 0.03, 0.02], [0.30, -0.22, 0.0205])
    for _ in range(50): w.control_tick(np.stack([p.apply()]))
    low = []
    def script():
        yield from p.squat(True)
        low.append(p.torso()[0][2])
        V = w.core.triangles(w.agents[k]['torso']).reshape(-1, 3); low.append(V[:, 2].min() + p.torso()[0][2])
        yield from p.goto(1, [0.30, -0.22, 0.25], T=1.0); _, q, _ = p.hand_pose(1)
        for i in range(80): p.set_hand(1, [0.30, -0.22, 0.09 - 0.03 * min(1, i / 40)], q_world=q); p.grip(1); yield
        low.append(p.held(1))
    run(w, [p], script())
    assert abs(low[0] - (bs.TORSO['z'] - bs.SQUAT['depth'])) < 1e-3 and low[1] >= 0.0 and low[2] == w.objects[stone]['body']
    blob = w.save(); run(w, [p], p.wait(0.5)); a = w.state_hash()
    w2 = World.restore(blob, 2); p2 = Puppet(w2, k); p2.row = p.row.copy(); p2.posture = 1
    run(w2, [p2], p2.wait(0.5)); assert w2.state_hash() == a
    def up():
        x, q, _ = p.hand_pose(1); yield from p.goto(1, x + [0, 0, 0.2], q=q, T=0.5)
        yield from p.squat(False)
    run(w, [p], up())
    assert abs(p.torso()[0][2] - bs.TORSO['z']) < 1e-3 and w.torso_shape[k] is None and np.array_equal(w.core.spec(w.agents[k]['torso'])['p'], np.float32([bs.TORSO['half_len'], bs.TORSO['radius']]))
    assert p.held(1) == w.objects[stone]['body']
    b = C.pack_cmd(C.zero_row(), (0, 0), 7, posture=3); assert C.unpack_cmds(np.frombuffer(b, C.CMD).copy(), 7)[4][0] == 'range'   # 2는 눕기(계약 v2)


def test_torso_follows_terrain_on_slopes():
    """지형 추종(A77, I05 '지형에 구속된 몸통'): 굴곡 있는 청크 (3, −2)에서 10 m 걷는 동안 몸통 높이가 발밑 땅 + 0.9 m에서 1 cm 안이다.
    그 사이 땅 높이가 5 cm 넘게 바뀐다. 쪼그리면 그 땅 + 0.9 − 0.75 m다. 비탈 중간 저장 → 복원 → 계속이 비트 동일하다."""
    from wsim.i_interface.puppet import Puppet, run
    w = World(seed=0, threads=2, detail_chunk=(3, -2)); ox, oy = w.origin
    k = w.add_agent(ox - 5.0, oy, 0.0); p = Puppet(w, k); errs, hs = [], []
    def rec():
        c = p.torso()[0]; g = w.ground(c[0], c[1]); errs.append(abs(c[2] - (g + bs.TORSO['z'] - w.core.squat_depth(k)))); hs.append(g)
    def walk():
        for i, _ in enumerate(p.walk_to(ox + 5.0, oy, 0.0, vmax=1.0)):
            if i % 10 == 0: rec()
            yield
    run(w, [p], walk())
    assert max(errs) < 0.01 and np.ptp(hs) > 0.05, (max(errs), np.ptp(hs))
    run(w, [p], p.squat(True)); errs.clear(); rec(); assert errs[-1] < 0.01
    blob = w.save(); run(w, [p], p.wait(0.5)); a = w.state_hash()
    w2 = World.restore(blob, 2); p2 = Puppet(w2, k); p2.row = p.row.copy(); p2.posture = 1
    run(w2, [p2], p2.wait(0.5)); assert w2.state_hash() == a
