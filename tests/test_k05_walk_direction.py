"""이동 방향별 몸 한계(A153, human-mind 보고: 뒷걸음·옆걸음이 앞으로 달리기와 같은 5 m/s까지 되고 비용도 같았다). 기준은 돌리기 전에 적었다:
- 평지에서 몸 기준 8 m/s 명령을 3초 주면 마지막 1초 평균 수평 속도가 앞 5.0, 뒤 3.0, 왼쪽 3.5, 뒤-왼 45° 3.22 m/s(타원 1/√((cos/0.6)² + (sin/0.7)²) × 5) ±3 %.
- 걷기 순 대사(walk_power): 1 m/s로 1초 가면 앞 60 kg × 1.9 J/kg/m = 114 W, 뒤 2배, 옆 3배, 몸통이 90° 돈 채 몸 앞으로 가면 앞과 같다.
  3 m/s(달리기)면 앞 60 × 4.2 × 3 = 756 W, 뒤 1.35배. 모두 ±1e-9 상대."""
import numpy as np
import pytest
from origo.w_world.world import World
from origo.b_body.physiology import walk_power


def speed(direction):
    w = World(seed=0, threads=2, heights=np.zeros((257, 257))); w.add_agent(0, 0, 0); t = w.agents[0]['torso']
    r = np.zeros((1, 31), np.float32); r[0, 9] = r[0, 13] = 1; r[0, 0:2] = 8.0 * np.asarray(direction)
    for _ in range(200): w.control_tick(r)
    p0 = w.core.poses64(np.array([t], np.uint32))[0, :2]
    for _ in range(100): w.control_tick(r)
    return np.linalg.norm(w.core.poses64(np.array([t], np.uint32))[0, :2] - p0)


@pytest.mark.parametrize('d,want', [((1, 0), 5.0), ((-1, 0), 3.0), ((0, 1), 3.5), ((-0.5 ** 0.5, 0.5 ** 0.5), 5 / np.hypot(0.5 ** 0.5 / 0.6, 0.5 ** 0.5 / 0.7))])
def test_speed_cap_by_direction(d, want):
    v = speed(d); assert abs(v / want - 1) <= 0.03, (d, v, want)


def test_walk_cost_by_direction():
    q0 = np.array([[1.0, 0, 0, 0]]); q90 = np.array([[np.cos(np.pi / 4), 0, 0, np.sin(np.pi / 4)]])
    P = lambda dx, dy, q: float(walk_power(np.array([dx]), np.array([dy]), q, 1.0)[0])
    assert P(1, 0, q0) == pytest.approx(114.0, rel=1e-9)
    assert P(-1, 0, q0) == pytest.approx(228.0, rel=1e-9) and P(0, 1, q0) == pytest.approx(342.0, rel=1e-9)
    assert P(0, 1, q90) == pytest.approx(114.0, rel=1e-9)
    assert P(3, 0, q0) == pytest.approx(756.0, rel=1e-9) and P(-3, 0, q0) == pytest.approx(756.0 * 1.35, rel=1e-9)
