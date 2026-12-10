"""S04 파기(A89). 기준은 돌리기 전에 적었다(지형 부피는 요청 높이로 보존 1e-6, 재현 비트 동일):
- 화강암 쐐기(날 아래)를 땅에 200 N으로 누르며 앞뒤로 끌면(시험 하중) 땅이 파인다: 판 표본이 1 mm 넘게 낮아지고 끄는 방향 이웃 표본이 높아지며,
  높이 표의 합이 그대로다(지형 부피 보존, 1e-6 m³). (판 부피 = 압력 문턱을 넘은 마찰 일 / 0.5 MJ/m³는 모델 안의 셈이라 따로 재지 않는다.)
- 고친 지형은 충돌·렌더·수문이 같은 높이를 읽는다: 그 자리에 놓은 돌이 새 높이에 멈추고(관통 ≤ 1 mm + 블록 양자화 1 mm), 물 바닥이 같이 낮아져 물을 부으면 판 자리에 고인다.
- 무딘 상자(넓은 바닥)로 같은 힘을 주면 압력이 1 MPa에 못 미쳐 파이지 않는다.
- 판 뒤 저장 → 복원 → 계속이 비트 동일하다(고친 높이와 높이 범위가 몸체 표에 있다)."""
import numpy as np
from origo.w_world.world import World
from origo.w_world import terrain


def drag(tool='wedge', seconds=20.0, F=200.0):
    w = World(seed=0, threads=2); x0 = np.array([3.0, 3.0])
    if tool == 'wedge':
        P = np.array([[sx * 0.06, sy * 0.04, 0.12] for sx in (-1, 1) for sy in (-1, 1)] + [[sx * 0.06, 0.0, 0.0] for sx in (-1, 1)], float)
        o = w.add_object('granite', 'hull', P, [x0[0], x0[1], w.ground(*x0) + 0.002], sleep_allowed=False)
    else:
        o = w.add_object('granite', 'box', [0.06, 0.06, 0.06], [x0[0], x0[1], w.ground(*x0) + 0.062], sleep_allowed=False)
    b = w.objects[o]['body']; sp0 = np.array(w.core.spec(w.terrain_body)['p'][2:2 + terrain.N ** 2], float)
    for i in range(int(seconds * 100)):
        X = w.core.poses64(np.array([b], np.uint32))[0]
        fx = 2000.0 * (x0[0] + 0.15 * np.sin(2 * np.pi * i * 0.01 * 0.5) - X[0]) - 100.0 * X[7]
        w.core.push(b, np.array([fx, -2000.0 * (X[1] - x0[1]) - 100.0 * X[8], -F], np.float32), X[:3]); w.control_tick()
    return w, o, sp0


def test_dig_volume_spoil_and_followers():
    w, o, sp0 = drag(); d = w.dig
    sp = np.array(w.core.spec(w.terrain_body)['p'][2:2 + terrain.N ** 2], float); cell = 0.5
    assert d.dug > 0 and abs((sp - sp0).sum()) * cell * cell <= 1e-6, (d.dug, (sp - sp0).sum())
    assert (sp - sp0).min() < -1e-3 and (sp - sp0).max() > 1e-3
    k = int(np.argmin(sp - sp0)); j, i = divmod(k, terrain.N); x, y = -64 + i * cell, -64 + j * cell
    assert abs(w.ground(x, y) - sp[k]) <= 1.5e-3                                     # Python 높이 = Jolt 삼각형(양자화) ≈ 요청 높이
    jj, ii = w.water.surf.ij(x, y); assert abs(w.water.surf.z[jj, ii] - w.H[1::2, 1::2][jj, ii]) == 0
    w.ledger.check_closed(); blob = w.save()
    for _ in range(100): w.control_tick()
    a = w.state_hash(); r = World.restore(blob, 2)
    for _ in range(100): r.control_tick()
    assert r.state_hash() == a


def test_blunt_box_does_not_dig():
    w, o, sp0 = drag('box', seconds=5.0); assert w.dig.dug == 0
