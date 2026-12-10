"""선 자리 지키기(B_REQUIREMENTS BM7 ①·①b). 기준은 돌리기 전에 적었다:
① 오른손이 몸 앞에서 앞(+x) 정적 벽을 약 45 N으로 10초 밀면(어깨가 몸 가운데에서 옆으로 떨어져 있어 몸통을 돌리는 짐, 톱질과 같은 꼴)
   몸통 방향 변화 ≤ 0.5°, 위치 변화 ≤ 1 cm.
①b 오른손을 공중에서 몸 앞 x 0.22 ↔ 0.52 m로 0.6 s씩 10번 오가면 몸통 방향 변화 ≤ 0.2°, 위치 변화 ≤ 5 mm
   (고치기 전: ①은 0.22°로 통과, ①b는 9번에 1.1°로 실패. 몸통 흐름은 정적인 짐보다 팔 휘두르기에서 쌓였다)."""
import numpy as np
from origo.w_world.world import World
from origo.i_interface.puppet import Puppet
from origo.i_interface import body_spec as bs
from origo.o_optics.scene import quat_mat
from origo.experiments.exp01 import step


def drift(p, c0, q0):
    """몸통 방향 변화(°)와 수평 위치 변화(m). 몸통은 z 둘레로만 돈다(x·y 회전은 구속)."""
    c1, q1 = p.torso(); yaw = lambda q: 2 * np.arctan2(q[3], q[0])
    return np.degrees(abs(np.remainder(yaw(q1) - yaw(q0) + np.pi, 2 * np.pi) - np.pi)), np.linalg.norm((c1 - c0)[:2])


def scene():
    w = World(seed=0, threads=2); w.core.set_params({'hold_k': 5.0})   # 기본은 꺼짐(A112: 쥐기 여유를 고칠 때까지)
    k = w.add_agent(0.0, 0.0, 0.0); p = Puppet(w, k); return w, p, dict(world=w, puppet=p)


def test_bm7_torso_holds_under_hand_push():
    w, p, sc = scene()
    p.set_hand(1, [0.35, -0.2, 1.1]); step(sc, p.wait(1.5))     # 손을 몸 앞으로
    x, q, _ = p.hand_pose(1); R = quat_mat(np.asarray(q)[None])[0]
    ext = np.abs(R[0]) @ np.asarray(bs.HAND['half'])            # 손 상자의 세계 x 반폭
    face = x[0] + ext + 0.005
    w.add_object('granite', 'box', [0.05, 0.1, 0.1], [face + 0.05, x[1], x[2]], static=True)
    p.set_hand(1, [face - ext + 0.015, x[1], x[2]], q_world=q)   # 벽 너머 1.5 cm × 손 강성 3,000 N/m ≈ 45 N
    step(sc, p.wait(1.0))
    c0, q0 = p.torso(); F = []
    def tick():
        hx, _, _ = p.hand_pose(1); c, qt = p.torso(); Rt = quat_mat(np.asarray(qt)[None])[0]
        F.append(bs.DRIVE['K'] * (Rt @ p.row[6:9] + c - hx)[0])  # 손 위치 서보가 내는 x 힘(손이 멈춰 있어 감쇠 몫은 없다)
    step(sc, p.wait(10.0), on_tick=tick)
    assert 35 < np.median(F) < 55, np.median(F)
    dyaw, dxy = drift(p, c0, q0)
    assert dyaw <= 0.5 and dxy <= 0.01, (dyaw, dxy)


def test_bm7_torso_holds_under_arm_strokes():
    w, p, sc = scene()
    q = p.hand_pose(1)[1]; p.set_hand(1, [0.22, -0.3, 1.05], q_world=q); step(sc, p.wait(2.0))
    c0, q0 = p.torso()
    for _ in range(10):
        for x in (0.52, 0.22): step(sc, p.goto(1, np.array([x, -0.3, 1.05]), q=q, T=0.6))
    dyaw, dxy = drift(p, c0, q0)
    assert dyaw <= 0.2 and dxy <= 0.005, (dyaw, dxy)
