"""나무 결(S01 축약 '나무 결은 방향별 강도', EXP02). 기준은 돌리기 전에 적었다:
- 쪼개기: 6 × 6 × 20 cm 통나무를 세워 결 끝(위)에 부싯돌 쐐기를 날을 아래로 8 m/s로 내리치면 10번 안에 결을 따라 둘로 갈라진다.
  갈라진 면의 법선은 결과 수직이다(±10°). 두 토막 질량 합 + 분진 = 처음 질량(A).
- 같은 쐐기로 눕힌 통나무 옆을 날이 결을 가로지르게 10번 치면 갈라지지 않는다. 둥근 돌로 결 끝을 10번 쳐도 갈라지지 않는다.
- 절단: 같은 날(0.19 kg 쐐기)·같은 힘(100 N으로 누르고 ±3 cm 목표로 왕복)으로 문지르면 결을 품는 홈(켜기)이 결을 끊는 홈(자르기)보다 1.5배 넘게 빨리 잘린다(물성 비 2.5).
- 결은 조각에 이어진다(몸체 좌표 같은 벡터)."""
import numpy as np
from origo.w_world.world import World
from origo.experiments.common import prism
from origo.m_matter import materials


def wedge_pts(L=0.06, H=0.08, T=0.03):
    """날이 y 방향, 아래(z = 0)인 쐐기. 등(위)은 두께 T."""
    return np.array([[x, y, z] for y in (-L / 2, L / 2) for x, z in ((0.0, 0.0), (-T / 2, H), (T / 2, H))])


def strike(w, tool, target_top, v=8.0, n=10, quat=(1, 0, 0, 0)):
    """도구를 대상 위 2 cm에 두고 아래로 v로 친다(n번). 갈라지면 멈춘다. 친 횟수와 갈라졌는지."""
    tb = w.objects[tool]['body']; wood = lambda: sum(v['material'] == 'wood' and v['body'] is not None for v in w.objects.values()); n0 = wood()
    for i in range(n):
        w.core.set_pose(tb, np.array([target_top[0], target_top[1], target_top[2] + 0.02]), np.array(quat, np.float32))
        w.core.set_velocity(tb, np.array([0, 0, -v], np.float32), np.zeros(3, np.float32))
        for _ in range(30): w.control_tick()
        if wood() > n0: return i + 1, True
    return n, False


def log_world(lying=False):
    w = World(seed=0, threads=2)
    if lying: log = w.add_object('wood', 'hull', prism((0.2, 0.06), (0.2, 0.06), 0.06), [0, 0, 0.0005])     # 결 = x
    else: log = w.add_object('wood', 'hull', prism((0.06, 0.06), (0.06, 0.06), 0.2), [0, 0, 0.0005])       # 결 = z
    return w, log


def test_wedge_splits_end_grain_along_grain():
    w, log = log_world(); m0 = w.ledger[('object', log)]
    wd = w.add_object('flint', 'hull', wedge_pts(), [0, 0, 0.3], sleep_allowed=False)
    k, split = strike(w, wd, [0, 0, 0.2005])
    assert split and k <= 10, k
    pieces = [o for o, v in w.objects.items() if v['material'] == 'wood' and v['body'] is not None]
    assert len(pieces) == 2
    m = sum(w.ledger[('object', o)] for o in pieces) + w.ledger[w.dust('wood')]
    assert abs(m - m0) <= 1e-9 * m0
    ent = [e for e in w.fracture.log if e[1] == log]; assert ent
    g = w.objects[log]['grain']
    for o in pieces: assert np.allclose(w.objects[o]['grain'], g)
    V0, _ = w.mesh_world(pieces[0]); V1, _ = w.mesh_world(pieces[1])
    gap = V1.mean(0) - V0.mean(0); gap[2] = 0                           # 두 토막이 결(z)에 수직으로 떨어져 있다
    assert np.linalg.norm(gap) > 0.01
    w.ledger.check_closed()


def test_no_split_across_grain_or_with_blunt_stone():
    w, log = log_world(lying=True)                                         # 날(y)이 결(x)을 가로지르는 옆 타격
    wd = w.add_object('flint', 'hull', wedge_pts(), [0, 0, 0.3], sleep_allowed=False)
    assert not strike(w, wd, [0, 0, 0.0605])[1]
    w, log = log_world()
    stone = w.add_object('granite', 'sphere', 0.03, [0, 0, 0.3], sleep_allowed=False)
    m_stone = w.ledger[('object', stone)]
    assert not strike(w, stone, [0, 0, 0.2305], v=8.0 * np.sqrt(0.19 / m_stone))[1]   # 같은 운동 에너지


def test_rip_cuts_faster_than_crosscut():
    def cut_time(grain_along_slide):
        w = World(seed=0, threads=2)
        blk = w.add_object('wood', 'box', [0.03, 0.05, 0.004], [0, 0, 0.0045], grain=[0, 1, 0] if grain_along_slide else [1, 0, 0], sleep_allowed=False)
        for c, h in (([0.0405, 0, 0.002], [0.01, 0.07, 0.002]), ([-0.0405, 0, 0.002], [0.01, 0.07, 0.002]), ([0, 0.0605, 0.002], [0.03, 0.01, 0.002]), ([0, -0.0605, 0.002], [0.03, 0.01, 0.002])):
            w.add_object('granite', 'box', h, c, static=True)                  # 낮은 울타리(나무가 밀려나지 않게, 날보다 낮다)
        bl = w.add_object('flint', 'hull', wedge_pts(), [0, 0, 0.0086], sleep_allowed=False); b = w.objects[bl]['body']   # 0.19 kg 쐐기(가벼운 날은 큰 힘에 바닥을 뚫는다)
        sp = w.core.spec(b); w.core.set_mass_props(b, float(sp['mass']), (np.array(sp['inertia'], np.float32) * 1000).astype(np.float32))   # 무거운 손잡이에 물린 날(자세를 지킨다)
        wood = lambda: sum(v['material'] == 'wood' and v['body'] is not None for v in w.objects.values()); n0 = wood()
        for i in range(3000):                                            # 30초: 100 N로 누르며(날 압력 약 9 MPa: 두 결 문턱 위) y ±3 cm 목표로 끈다(손 임피던스처럼 3,000 N/m, 상한 120 N)
            X = w.core.poses64(np.array([b], np.uint32))[0]; x = w.mesh_world(bl)[0].mean(0)
            yt = 0.03 * np.sin(2 * np.pi * i * 0.01 / 0.5); fx = -3000 * x[0] - 60 * X[7]; fy = 3000 * (yt - x[1]) - 60 * X[8]   # 마찰(약 50 N)을 넘게 끈다
            w.core.set_velocity(b, X[7:10].astype(np.float32), np.zeros(3, np.float32))   # 손처럼 날 자세를 잡는다(회전만 멈춘다)
            w.core.push(b, np.array([np.clip(fx, -120, 120), np.clip(fy, -120, 120), -100.0], np.float32), x)
            w.control_tick()
            if wood() > n0: return (i + 1) * 0.01
        return np.inf
    t_rip, t_cross = cut_time(True), cut_time(False)
    assert t_rip * 1.5 < t_cross, (t_rip, t_cross)
