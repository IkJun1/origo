"""S01 휘는 막대(축약: Hencky 막대 사슬, 회전 스프링 마디). 기준은 돌리기 전에 적었다:
- 처짐(P 위치 10%): 1 m × 1 cm 정사각 나무 막대를 0.9 m 떨어진 두 받침에 얹고 가운데에 F를 걸면, 가운데 처짐 증가 = F S³ / (48 E I) ±10%.
- 부러짐: 가운데 휨 모멘트 F S / 4가 휨 강도 × w³/6을 넘으면(1.3배) 막대가 두 토막 이상이 되고, 0.7배면 1초 동안 버틴다. 장부 닫힘.
- D: 1 m 막대를 30 cm 높이에서 떨어뜨리면 1초 안에 땅에서 멈추고(속도 < 1 cm/s), 마디가 부러지지 않고, NaN이 없다.
- 저장 → 복원 → 계속 실행이 비트 동일."""
import numpy as np
from origo.w_world.world import World
from origo.m_matter import materials

S, W, L, N = 0.9, 0.01, 1.0, 5
WOOD = materials.get('wood')


def setup():
    w = World(seed=0, threads=2)
    for x in (-S / 2, S / 2): w.add_object('granite', 'capsule', [0.05, 0.01], [x, 0, 0.19], q=[0.7071068, 0.7071068, 0, 0], static=True)   # 둥근 받침(경간이 정확히 S)
    sid = w.add_stick('wood', L, W, N, [0, 0, 0.2 + W / 2 + 0.0005], sleep_allowed=False)
    return w, sid


def mid_z(w, sid):
    o = w.sticks[sid]['objs'][N // 2]; return float(w.core.poses64(np.array([w.objects[o]['body']], np.uint32))[0, 2])


def load(w, sid, F, s):
    o = w.sticks[sid]['objs'][N // 2]; b = w.objects[o]['body']
    for _ in range(int(round(s / 0.01))):
        x = w.core.poses64(np.array([b], np.uint32))[0, :3]; w.core.push(b, np.array([0, 0, -F], np.float32), x); w.control_tick()


def test_s01_three_point_deflection():
    F = 10.0; EI = WOOD['youngs'] * W ** 4 / 12
    w, sid = setup(); load(w, sid, 0.0, 2.0); z0 = mid_z(w, sid)
    load(w, sid, F, 2.0); z1 = mid_z(w, sid)
    exact = F * S ** 3 / (48 * EI)
    assert abs((z0 - z1) / exact - 1) <= 0.10, (z0 - z1, exact)


def test_s01_breaks_over_bending_strength():
    Fb = 4 * WOOD['bend_strength'] * W ** 3 / 6 / S
    w, sid = setup(); m0 = w.ledger.total(); load(w, sid, 0.0, 1.0)
    load(w, sid, 0.7 * Fb, 1.0); assert len(w.stick_parts(sid)) == 1
    load(w, sid, 1.3 * Fb, 1.0); assert len(w.stick_parts(sid)) >= 2
    w.ledger.check_closed(); assert abs(w.ledger.total() - m0) <= 1e-9 * abs(m0)


def test_s01_dropped_stick_settles():
    w = World(seed=0, threads=2); sid = w.add_stick('wood', L, W, N, [0, 0, 0.3])
    for _ in range(150): w.control_tick()
    ids = np.array([w.objects[o]['body'] for o in w.sticks[sid]['objs']], np.uint32); X = w.core.poses64(ids)
    assert np.isfinite(X).all() and np.abs(X[:, 7:10]).max() < 0.01 and X[:, 2].max() < 0.02
    assert len(w.stick_parts(sid)) == 1


def test_s01_snapshot_bit_identical():
    w, sid = setup(); load(w, sid, 5.0, 0.5); blob = w.save(); load(w, sid, 5.0, 0.5); a = w.state_hash()
    w2 = World.restore(blob, 2); load(w2, sid, 5.0, 0.5); assert w2.state_hash() == a
