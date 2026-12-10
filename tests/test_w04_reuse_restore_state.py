"""지운 몸체 번호를 다시 쓰는 새 몸체, 저장 → 복원이 코어의 곁 상태(촉각 온도·마찰 자리·접촉 쌍·걷는 힘)를 옮기는가(A130).
기준(돌리기 전에 적었다. 고치기 전에는 넷 다 실패하는 것을 재현 스크립트로 확인했다):
- 700 K로 느끼던 막대를 지우고 같은 번호에 찬 막대(열 모듈이 추적하지 않음)를 손바닥 밑에 두면 0.5초 동안 손 칸 온도가 모두 293.15 ± 1 K(고치기 전 700 K).
- 상자를 지우고 같은 번호의 새 상자를 같은 돌판에 바로 닿게 두면 새 상자–돌판 시작 사건이 나오고, 쌍 사건의 몸체 번호가 모두 지금 있는 물체다(고치기 전: 시작 사건 없음, 지운 몸체 번호).
- 손바닥 밑 450 K 마찰 자리를 누른 채 열 주기(50 스텝) 가운데에서 저장 → 복원하면 6 제어 틱 동안 손 칸 최고 온도가 계속 돌린 쪽과 같다(고치기 전 293.2 K).
- 달아나는 토끼를 저장 → 복원하면 1·5·20 제어 틱 뒤 상태 해시가 계속 돌린 쪽과 같다(고치기 전 첫 틱부터 다름: 걷는 힘이 저장에 없었다)."""
import numpy as np
from origo.w_world.world import World
from origo.experiments.exp01 import step
from test_b14_hot_spot_touch import setup, hand_T, HALF
from test_exp07_hunting import hare_world, track


def test_removed_hot_body_temperature_not_inherited():
    w, p, sc, o, _ = setup(False); w.heat.bodies.pop(o, None)
    b = w.objects[o]['body']; w.core.set_temps(np.array([b], np.uint32), np.array([700.0], np.float32))
    step(sc, p.wait(0.05)); assert hand_T(w).max(initial=0) > 690                       # 옛 막대는 뜨겁게 느낀다
    c = w.centroids([o])[0]; w.remove_object(o, w.dust('granite'))
    n = w.add_object('granite', 'box', list(HALF), list(c), sleep_allowed=False)
    assert (w.objects[n]['body'] & 0x7FFFFF) == (b & 0x7FFFFF) and n not in w.heat.bodies   # 같은 번호, 열 모듈 밖
    T = []; step(sc, p.wait(0.5), on_tick=lambda: T.extend(hand_T(w)))
    assert T and np.all(np.abs(np.array(T) - 293.15) <= 1.0), max(T)


def test_removed_body_contact_not_inherited():
    w = World(seed=0, threads=1)
    w.add_object('granite', 'box', [0.5, 0.5, 0.05], [0, 0, 0.05], static=True)
    a = w.add_object('granite', 'box', [0.05, 0.05, 0.05], [0, 0, 0.1505], sleep_allowed=False)
    for _ in range(30): w.control_tick(np.zeros((0, 31)))
    ba = w.objects[a]['body']; w.remove_object(a, w.dust('granite'))
    n = w.add_object('granite', 'box', [0.05, 0.05, 0.05], [0.2, 0, 0.1499], sleep_allowed=False); bn = w.objects[n]['body']
    assert (bn & 0x7FFFFF) == (ba & 0x7FFFFF)
    starts, ids = [], set()
    for _ in range(5):
        w.control_tick(np.zeros((0, 31)))
        for r in w.events['start']: starts += [int(x) for row in r for x in row[1:3]]
        for r in w.events['pairs']: ids |= {int(x) for row in r for x in row[0:2]}
    assert bn in starts and ids and all(i in w.body_obj for i in ids), (starts, ids)


def test_restore_keeps_touch_temperature():
    w, p, sc, o, _ = setup(True); b = w.heat.bodies[o]; track_ = list(b.f_track)
    while w.clock.tick % 50 != 45: w.control_tick(p.apply()[None])
    b.start_spot(); b.spot_T[:] = 450.0; b.spot_A = 1e-4; b.f_track = list(track_); b.f_w = [1.0]
    for _ in range(4): w.control_tick(p.apply()[None])                                   # 열 주기에 코어로 보내고 15 스텝 더
    assert w.clock.tick % 50 == 15 and hand_T(w).max(initial=0) > 400
    blob = w.save(); rows, a = [], []
    for _ in range(6): r = p.apply(); rows.append(r.copy()); w.control_tick(r[None]); a.append(hand_T(w).max(initial=0))
    w2 = World.restore(blob, 2); c = []
    for r in rows: w2.control_tick(r[None]); c.append(hand_T(w2).max(initial=0))
    assert a == c, (a, c)


def test_restore_fleeing_hare_bit_identical():
    w, o = hare_world(); w.animals.a[o]['mode'] = 'flee'; w.animals.a[o]['threat'] = np.array([2.0, 0.0])
    track(w, o, 7); blob = w.save(); w2 = World.restore(blob, 2)
    assert np.linalg.norm(w.core.poses64(np.array([w.objects[o]['body']], np.uint32))[0, 7:9]) > 0.3   # 달리는 중
    for n in (1, 4, 15):
        track(w, o, n); track(w2, o, n); assert w.state_hash() == w2.state_hash(), n
