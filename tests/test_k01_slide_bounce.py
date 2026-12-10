"""K01 경사 미끄럼·멈춤·반발을 P 표와 대조한다(13.3절 K01 ◐). 기준은 돌리기 전에 적었다(P: 위치·속도 10%):
- 미끄럼: 정지 마찰보다 가파른 경사(화강암 위 화강암 35°, μ = √(0.5·0.5) = 0.5; 얼음 위 얼음 10°, μ = 0.05)에 놓은 상자가 1초 동안 간 거리
  = ½ g (sin θ − μ cos θ) t² ±10%.
- 멈춤: 완만한 경사(화강암 20°, tan θ = 0.36 < μ)에 놓은 상자는 2초 동안 1 mm 넘게 움직이지 않는다.
- 반발: 1 m에서 떨어뜨린 공이 화강암 판에서 튀는 속도 / 닿는 속도 = 반발 계수(두 재료 중 큰 값: 나무 공 0.3) ±10%.
  화강암 공(0.1)은 알려진 어긋남이다(A93: Jolt e_eff² ≈ e² + 0.0028 → 0.112, 보정하면 실험 5개의 결과가 바뀌어 보정하지 않았다). strict xfail로 남긴다.
  닿는 속도 = √(2 g h), 튀는 속도 = √(2 g × 튄 꼭대기 높이). (Jolt의 기본 결합: 마찰 √(μ₁μ₂), 반발 max(e₁, e₂). 재료 표가 이 결합을 전제한다.)"""
import numpy as np
import pytest
from origo.w_world.world import World

G = 9.81


def incline(material, th):
    w = World(seed=0, threads=2); q = [np.cos(th / 2), 0, np.sin(th / 2), 0]                  # y축 둘레: +x 쪽이 낮다
    R = np.array([[np.cos(th), 0, np.sin(th)], [0, 1, 0], [-np.sin(th), 0, np.cos(th)]])
    c = np.array([0.0, 0.0, 2.0]); w.add_object(material, 'box', [1.5, 0.5, 0.05], c, q=q, static=True)
    o = w.add_object(material, 'box', [0.05] * 3, c + R @ [-1.0, 0, 0.1 + 1e-4], q=q, sleep_allowed=False)
    return w, o, R[:, 0]


def pos(w, o): return w.core.poses64(np.array([w.objects[o]['body']], np.uint32))[0][:3]


def test_box_slides_down_steep_incline():
    for mat, deg, mu in (('granite', 35.0, 0.5), ('ice', 10.0, 0.05)):
        th = np.radians(deg); w, o, ax = incline(mat, th)
        for _ in range(2): w.control_tick()                                                    # 닿을 때까지(0.1 mm 위)
        x0 = pos(w, o)
        for _ in range(100): w.control_tick()
        s = (pos(w, o) - x0) @ ax; want = 0.5 * G * (np.sin(th) - mu * np.cos(th)) * 1.0 ** 2
        assert abs(s / want - 1) <= 0.10, (mat, s, want)


def test_box_stays_on_gentle_incline():
    w, o, ax = incline('granite', np.radians(20.0))
    for _ in range(10): w.control_tick()
    x0 = pos(w, o)
    for _ in range(200): w.control_tick()
    assert np.linalg.norm(pos(w, o) - x0) <= 1e-3


def bounce(mat, e):
    w = World(seed=0, threads=2); w.add_object('granite', 'box', [0.5, 0.5, 0.05], [0, 0, 1.0], static=True)
    o = w.add_object(mat, 'sphere', 0.05, [0, 0, 1.1 + 1.0], sleep_allowed=False); b = w.objects[o]['body']
    z_hit = 1.05 + 0.05; zs = []; up = False
    for _ in range(150):
        w.control_tick(); X = w.core.poses64(np.array([b], np.uint32))[0]
        if X[9] > 0: up = True
        if up: zs.append(X[2])
        if up and X[9] < 0: break
    vin = np.sqrt(2 * G * 1.0); vout = np.sqrt(2 * G * (max(zs) - z_hit))      # 닿는 속도는 낙하 높이, 튀는 속도는 꼭대기 높이에서(제어 틱 표본은 충돌 순간을 놓친다)
    assert abs(vout / vin / e - 1) <= 0.10, (mat, vout, vin, e)


def test_bounce_speed_ratio_is_restitution():
    bounce('wood', 0.3)


@pytest.mark.xfail(strict=True, reason='A93: Jolt e_eff² ≈ e² + 0.0028, 화강암 0.1 → 0.112(보정하지 않음)')
def test_low_restitution_bounce_known_bias():
    bounce('granite', 0.1)
