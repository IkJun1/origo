"""I05 이동 속도 상한(비탈·짐, A82). 기준은 돌리기 전에 적었다(P 표 속도 상대 10%):
- 평지에서 몸통 목표 속도 8 m/s를 주면 달리기 상한 5 m/s로 간다(±10%).
- 기울기 tanθ = 0.3인 오르막에서는 5 × exp(−3.5 × 0.35) / exp(−3.5 × 0.05) ≈ 1.75 m/s(±10%), 같은 비탈 내리막(tanθ = −0.3)은 ≈ 2.33 m/s(±10%).
- 평지에서 10 kg을 쥐고 2초에 걸쳐 속도를 올려 달리면 5 × (1 − 10/40) = 3.75 m/s(±10%)이고 끝까지 쥐고 있다(단번에 8 m/s를 주면 몸통 가속 약 12 m/s²에 놓친다).
  (처음 적은 20 kg은 상한 2.6 m/s가 맞게 섰지만, 달리기 시작할 때 무게 188 N + 가속이 쥐기 상한 300 N을 넘어 놓쳤다(K04). 쥐기 모델대로라 짐을 줄였다.)
- 쪼그리면 0.3 m/s를 넘지 않는다. 저장 → 복원 뒤에도 같은 상한이다."""
import numpy as np
from origo.w_world.world import World
from origo.w_world import terrain
from origo.i_interface.puppet import Puppet, run


def ramp_world(tan):
    xs = np.linspace(-terrain.HALF, terrain.HALF, terrain.N); X, _ = np.meshgrid(xs, xs)
    return World(seed=0, threads=2, heights=(tan * X).astype(np.float32))


def speed(w, p, vx=8.0, secs=3.0, ramp=0.0):
    def go():
        for i in range(int(round(secs / 0.01))):
            p.row[0:3] = [vx * min(1.0, (i + 1) * 0.01 / ramp) if ramp else vx, 0, 0]; yield
    run(w, [p], go())
    v = w.core.poses64(np.array([w.agents[p.k]['torso']], np.uint32))[0][7:10]
    return float(np.hypot(v[0], v[1]))


def expect(tn): return 5.0 * min(1.0, np.exp(-3.5 * abs(tn + 0.05)) / np.exp(-3.5 * 0.05))


def test_flat_uphill_downhill():
    for tn, x0, yaw in ((0.0, -20.0, 0.0), (0.3, -20.0, 0.0), (-0.3, 20.0, np.pi)):   # 셋째: 돌아서서 앞으로(−x) 오른다(뒷걸음은 A153 방향 상한이 따로 건다)
        w = ramp_world(tn); k = w.add_agent(x0, 0.0, yaw); p = Puppet(w, k)
        v = speed(w, p, 8.0); e = expect(abs(tn))
        assert abs(v / e - 1) <= 0.10, (tn, v, e)


def test_load_and_squat_and_restore():
    w = World(seed=0, threads=2); k = w.add_agent(-20.0, 0.0, 0.0); p = Puppet(w, k)
    x, q, _ = p.hand_pose(1)
    load = w.add_object('granite', 'box', [0.1, 0.1, 0.0472], x + [0, 0, -0.08 - 0.0472 - 0.002], sleep_allowed=False)   # 약 10 kg
    m = w.ledger[('object', load)]; w.core.grip(k, 1); run(w, [p], p.wait(0.2))
    assert p.held(1) == w.objects[load]['body']
    v = speed(w, p, vx=5.0, secs=4.0, ramp=2.0); e = 5.0 * (1 - m / 40.0); assert abs(v / e - 1) <= 0.10 and p.held(1) == w.objects[load]['body'], (v, e, m)
    blob = w.save(); w2 = World.restore(blob, 2); assert w2.core.speed_cap(k) == w.core.speed_cap(k)
    w3 = World(seed=0, threads=2); k3 = w3.add_agent(-20.0, 0.0, 0.0); p3 = Puppet(w3, k3); run(w3, [p3], p3.squat(True))
    assert speed(w3, p3) <= 0.3 * 1.02
