"""K04·I05: 쥐기는 손이 닿거나 5 mm 안일 때만 생기고, 10 ms 창 평균 힘·토크가 상한을 넘으면 풀린다(3.5절).
구동기 힘 상한, 몸통 속도 상한, 순간이동 없음(7.2·7.3절)."""
import numpy as np
import pytest
from conftest import run
from origo.w_world.world import World
from origo.i_interface import scripted, body_spec as bs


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
    from origo.i_interface.puppet import Puppet, run
    from origo.i_interface import contract as C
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
    from origo.i_interface.puppet import Puppet, run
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


def arm_frames(w, k=0):
    """몸통 기준 (위팔 L·R 회전행렬, 팔꿈치 L·R 위치, 어깨·손목 L·R 위치). 캡슐 축은 몸체 z."""
    a = w.agents[k]; X = w.core.poses64(np.array([a['torso'], *a['upper'], *a['fore']], np.uint32))
    from origo.o_optics.scene import quat_mat
    R = quat_mat(X[:, 3:7]); c = X[0, :3]; Rt = R[0]
    up = [Rt.T @ R[1 + h] for h in range(2)]
    p = lambda i, s: Rt.T @ (X[i, :3] + R[i][:, 2] * s - c)
    return up, [p(1 + h, -bs.UPPER['length'] / 2) for h in range(2)], [p(1 + h, bs.UPPER['length'] / 2) for h in range(2)], [p(3 + h, -bs.FORE['length'] / 2) for h in range(2)]


def rot_deg(A, B): return float(np.degrees(np.arccos(np.clip((np.trace(A.T @ B) - 1) / 2, -1, 1))))


def test_arm_twist_settles_and_elbow_hangs():
    """위팔 축 둘레 비틀림(손 위치를 바꾸지 않는 자유도)은 근육·연조직이 잡는다(A122). 기준은 고치기 전에 적었다:
    - 늘어뜨린 팔: 제자리에서 2 rad/s로 1.5초 돈 뒤 멈추면, 멈춘 뒤 1~3초 사이 위팔의 몸통 기준 회전이 10° 안이다(계속 돌지 않는다).
    - 굽힌 팔(오른손 몸통 앞 0.35, 오른쪽 0.2, 위 0.05 m): 1초 뒤부터 걷고 돌고(1 m/s, 1.5 rad/s 2초) 멈추는(1초) 동안 0.1초마다
      팔꿈치가 어깨–손목 선에서 몸통 아래·뒤쪽으로 나와 있다: 팔꿈치 방향과 (−x −z)의 선에 수직인 성분 사이 각이 45° 안이다.
    - 손 자리는 그대로 따른다: 굽힌 팔이 멈춘 뒤 손이 목표에서 3 cm 안."""
    w = one_agent(); w.core.set_vmax(0, bs.WALK); cmd = hold_cmd()
    cmd[0, 0:3] = [0, 0, 2.0]
    for _ in range(150): w.control_tick(cmd)
    cmd[0, 0:3] = 0
    for _ in range(100): w.control_tick(cmd)
    u0 = arm_frames(w)[0]
    for _ in range(200): w.control_tick(cmd)
    u1 = arm_frames(w)[0]
    assert max(rot_deg(u0[h], u1[h]) for h in range(2)) < 10.0, [rot_deg(u0[h], u1[h]) for h in range(2)]
    w = one_agent(); w.core.set_vmax(0, bs.WALK); carry = np.array([0.35, -0.2, 0.05]); cmd = hold_cmd(x=carry)
    for _ in range(100): w.control_tick(cmd)
    bad = []
    for i, v in enumerate([(1.0, 0, 1.5)] * 200 + [(0, 0, 0)] * 100):
        cmd[0, 0:3] = v; w.control_tick(cmd)
        if i % 10: continue
        _, el, sh, wr = arm_frames(w); u = wr[1] - sh[1]; u /= np.linalg.norm(u)
        perp = lambda d: (d - u * (d @ u)) / np.linalg.norm(d - u * (d @ u))
        e = perp(el[1] - sh[1]); n = perp(np.array([-1.0, 0, -1.0]))
        if np.degrees(np.arccos(np.clip(e @ n, -1, 1))) > 45: bad.append((i, round(float(np.degrees(np.arccos(np.clip(e @ n, -1, 1)))))))
    assert not bad, bad
    hx = w.core.poses64(np.array([w.agents[0]['hand'][1]], np.uint32))[0, :3]
    from origo.o_optics.scene import quat_mat
    T = w.core.poses64(np.array([w.agents[0]['torso']], np.uint32))[0]
    assert np.linalg.norm(quat_mat(T[None, 3:7])[0].T @ (hx - T[:3]) - carry) < 0.03


def test_arm_tone_holds_without_command():
    """팔을 제자리에 두는 힘은 A가 기본으로 건다(A124). C가 힘을 얼마 줘야 고정되는지 배울 필요가 없다. 기준은 고치기 전에 적었다:
    - 강성 0 명령(C '가만히', 목표 0): 손을 굽힌 자리(몸통 앞 0.35, 오른쪽 0.2, 위 0.05 m)에 둔 뒤 명령을 끊고 걷고(1 m/s 1.5초),
      걸으며 돌고(1.5 rad/s 1.5초) 서는(1초) 동안 손이 몸통 기준 처음 자리에서 3 cm 안, 손 자세 10° 안, 팔꿈치 5 cm 안이다.
    - 강성 1로 늘어뜨린 팔을 잡은 채(꼭두각시 기본) 같은 동작을 하면 손이 1 cm 안, 팔꿈치 3 cm 안이다(고치기 전 손 3.0 cm, 팔꿈치 8.0 cm).
    - 강성 0 명령에서 손을 옆으로 10 N 0.3초 밀면 근긴장이 버텨 3 cm 안이고, 늘어짐(limp)이면 근긴장이 없어 3 cm 넘게 밀린다.
      강성 0에 앞먹임 힘 10 N을 명령하면 근긴장이 비켜 3 cm 넘게 움직인다(7.1절 '강성 0이면 앞먹임 힘만', 고치기 전에 적었다).
      (처음에는 늘어짐을 같은 걷기로 적었는데 늘어지면 몸통도 영 명령이라 걷지 않아 시험이 되지 않았다. 고친 코드를 돌려 보고 알아 밀기로 바꿨다)"""
    from origo.o_optics.scene import quat_mat
    def hand_t(w):
        X = w.core.poses64(np.array([w.agents[0]['torso'], w.agents[0]['hand'][1]], np.uint32)); R = quat_mat(X[:, 3:7])
        return R[0].T @ (X[1, :3] - X[0, :3]), R[0].T @ R[1]
    def run_moves(w, cmd):
        x0, r0 = hand_t(w); e0 = arm_frames(w)[1][1]; worst = np.zeros(3)
        for v in [(1.0, 0, 0)] * 150 + [(1.0, 0, 1.5)] * 150 + [(0, 0, 0)] * 100:
            cmd[0, 0:3] = v; w.control_tick(cmd); x, r = hand_t(w)
            worst = np.maximum(worst, [np.linalg.norm(x - x0) * 100, rot_deg(r0, r), np.linalg.norm(arm_frames(w)[1][1] - e0) * 100])
        return worst
    w = one_agent(); w.core.set_vmax(0, bs.WALK); cmd = hold_cmd(x=[0.35, -0.2, 0.05])
    for _ in range(100): w.control_tick(cmd)
    cmd[0, 3:9] = 0; cmd[0, 23:25] = 0
    hand, rot, elbow = run_moves(w, cmd)
    assert hand < 3.0 and rot < 10.0 and elbow < 5.0, (hand, rot, elbow)
    from origo.i_interface.puppet import Puppet
    w = one_agent(); w.core.set_vmax(0, bs.WALK); cmd = Puppet(w, 0).apply()[None]
    for _ in range(20): w.control_tick(cmd)
    hand, rot, elbow = run_moves(w, cmd)
    assert hand < 1.0 and elbow < 3.0, (hand, rot, elbow)
    moved = []
    for limp, ff in ((False, False), (True, False), (False, True)):
        w = one_agent(); cmd = Puppet(w, 0).apply()[None]; cmd[0, 23:25] = 0
        for _ in range(20): w.control_tick(cmd)
        w.core.set_limp(0, limp); x0 = hand_t(w)[0]
        if ff: cmd[0, 28:31] = [0, 10.0, 0]
        for _ in range(30):
            if not ff: w.core.push(w.agents[0]['hand'][1], [0, 10.0, 0], pose(w, w.agents[0]['hand'][1])[:3])
            w.control_tick(cmd)
        moved.append(np.linalg.norm(hand_t(w)[0] - x0) * 100)
    assert moved[0] < 3.0 < min(moved[1], moved[2]), moved


GRIPPED = {'stick': ('wood', [0.15, 0.0125, 0.0125]), 'bar': ('granite', [0.15, 0.02, 0.02]), 'cube': ('granite', [0.02] * 3), 'plate': ('basalt', [0.2, 0.04, 0.006])}


def stick_in_hand(kind='stick'):
    """손 밑면(쥐는 면, 손 −z)을 x로 가로지르는 막대(stick: 0.30 × 0.025 × 0.025 m 나무, bar: 0.30 × 0.04 × 0.04 m 화강암)
    또는 작은 육면체(cube: 4 cm 화강암)를 쥔 개체."""
    w = one_agent(); hand = w.agents[0]['hand'][1]; p = pose(w, hand)
    mat, half = GRIPPED[kind]
    o = w.add_object(mat, 'box', half, p[:3] + [0, 0, -bs.HAND['half'][2] - half[2] - 0.001], sleep_allowed=False)
    w.core.grip(0, 1); assert w.core.gripped(0, 1) == w.objects[o]['body']
    for _ in range(5): w.control_tick(hold_cmd(x=[0.0, -bs.SHOULDER['y'], -0.2]))
    return w, o


def load_holds(kind, force=None, torque=None, sec=0.1):
    """쥔 물체 중심에 힘(N, 세계) 또는 짝힘 토크(N·m, 세계 축)를 sec 동안 건다. 끝까지 쥐고 있는가."""
    w, o = stick_in_hand(kind); b = w.objects[o]['body']
    for _ in range(int(round(sec / 0.01))):
        c = w.core.poses64(np.array([b], np.uint32))[0, :3]
        if force is not None: w.core.push(b, np.float32(force), c)
        if torque is not None:                                                     # 짝힘: 축에 수직인 두 점에 반대 힘
            t = np.asarray(torque, float); n = np.linalg.norm(t); ax = t / n                  # 힘은 수평(손바닥으로 밀지 않게): 점은 축에 수직인 위쪽 u, 힘은 ax × u
            u = np.array([0, 0, 1.0]) - ax[2] * ax if abs(ax[2]) < 0.9 else np.array([1.0, 0, 0]); u /= np.linalg.norm(u)
            v = np.cross(ax, u); F = v * n / (2 * 0.01)                             # 두 점 ±0.01 u에 ±F: 토크 = 2 × 0.01 × |F| = n
            w.core.push(b, np.float32(F), c + 0.01 * u); w.core.push(b, np.float32(-F), c - 0.01 * u)
        w.control_tick(hold_cmd(x=[0.0, -bs.SHOULDER['y'], -0.2]))
        if w.core.gripped(0, 1) < 0: return False
    return True


def test_grip_directional_limits():
    """쥐기 상한이 방향마다 다르다(A123, 사람 손 측정값). 기준은 고치기 전에 적었다. 막대는 손 밑면을 x로 가로지르고, 하중은 0.1초:
    - 막대 축(x) 방향: 150 N 유지, 260 N 놓침(축 방향은 마찰 한계 ≈ 200 N, 한 손 밀기·당기기 198 ± 87 N).
    - 손바닥에서 떼는 방향(아래, −z): 450 N 유지(예전 300 N에서 놓쳤다), 700 N 놓침(손잡이 빼앗김 세기 550~690 N).
    - 막대 축 둘레 비틀기(4 cm 화강암 막대): 3.0 N·m 유지, 6.5 N·m 놓침(마찰 200 N × 반지름 0.023 m ≈ 4.6 N·m. 45~50 mm 손잡이 최대 4.6~4.9 N·m).
      처음 기준은 2.5 cm 나무 막대에 1.5 유지·4.5 놓침이었다. 짝힘(push)은 막대 각속도로 먼저 적분되는데 Jolt 각속도 상한(47 rad/s)이
      관성이 작은 그 막대(쥔 동안 1.1e-4 kg·m²)에서 스텝마다 1.1e-4 × 47 / 0.002 ≈ 2.6 N·m 넘는 몫을 잘라 4.5 N·m를 걸 수 없었다(3, 4.5, 9 N·m 모두 쥐기 토크 2.67).
      관성이 4배인 막대(상한 ≈ 10 N·m)로 바꾸고 두 값의 상한 대비 몫을 조였다(유지 0.52 → 0.65, 놓침 1.55 → 1.41).
    - 막대를 꺾는 쪽(y축 둘레): 10 N·m 유지, 20 N·m 놓침(손목 15 N·m).
    - 작은 육면체(길지 않은 물체)는 예전대로: 떼는 방향 250 N 유지, 350 N 놓침."""
    assert load_holds('stick', force=[150.0, 0, 0]) and not load_holds('stick', force=[260.0, 0, 0])
    assert load_holds('stick', force=[0, 0, -450.0]) and not load_holds('stick', force=[0, 0, -700.0])
    assert load_holds('bar', torque=[3.0, 0, 0]) and not load_holds('bar', torque=[6.5, 0, 0])
    assert load_holds('stick', torque=[0, 10.0, 0]) and not load_holds('stick', torque=[0, 20.0, 0])
    assert load_holds('cube', force=[0, 0, -250.0]) and not load_holds('cube', force=[0, 0, -350.0])


def test_flat_plate_is_not_a_handle():
    """납작한 판은 자루가 아니다(A128). 기준은 고치기 전에 적었다. 현무암 판 40 × 8 × 1.2 cm를 손바닥에 눕혀(얇은 축 = 손바닥 법선, 긴 축 x) 쥐고
    긴 축 둘레로 9 N·m를 0.1초 비튼다 → 쥐고 있다. 판은 손바닥과 손가락 사이에 면으로 끼어 비틀면 면이 손을 밀어야 한다(모양이 막는다): 일반 상한 15 N·m.
    예전 판정은 관성만 봐서(가장 작은 관성 / 가운데 = 0.04 ≤ 0.35) 자루로 보고 마찰 200 N × 반지름 0.033 m ≈ 6.6 N·m에서 놓았다(EXP01: 얇은 조각이 톱질 중 1~1.8 N·m에 빠졌다).
    9 N·m는 Jolt 각속도 상한이 허락하는 짝힘(47 rad/s × 관성 6.1e-4 / 0.002 s ≈ 14 N·m) 안이다. 둥근 자루(정사각 단면 bar)는 위 시험대로 6.5 N·m에 놓는다."""
    assert load_holds('plate', torque=[9.0, 0, 0])
