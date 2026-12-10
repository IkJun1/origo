"""EXP02 목재(REQUIREMENTS 4절, M01 S01 S03 S04). 기준은 돌리기 전에 적었다:
- 스크립트 제어기가 손도끼로 세운 통나무의 결 끝을 20번 안에 결을 따라 둘로 쪼갠다(손도끼를 놓치지 않는다).
- 같은 손도끼로 같은 횟수(최소 10번) 눕힌 통나무 옆을 날이 결을 가로지르게 치면 갈라지지 않는다(결 방향이 결과를 바꾼다).
- 손바닥으로 받침돌 둘에 걸친 막대 가운데를 누르면 부러진다(S01 휨 강도).
- 장부 닫힘(A), NaN 0. 덜 갈라진 균열이 있는 채로 저장 → 복원 → 계속 실행이 비트 동일(S03)."""
import numpy as np
from origo.experiments import exp02
from origo.experiments.exp01 import step
from origo.w_world.world import World


def test_exp02_split_cross_and_break():
    sc = exp02.build(); rec = {}; w = sc['world']
    step(sc, exp02.script(sc, rec))
    k, split = rec['end_grain']; assert split and k <= 20 and rec['end_grain_held'], rec
    kc, split_c = rec['cross_grain']; assert not split_c and kc >= max(k, 10) and rec['cross_grain_held'], rec
    assert rec['stick_parts'] >= 2
    w.ledger.check_closed(); w.check_state((w.core.poses64(np.array(w.core.ids(), np.uint32)),))


def test_exp02_snapshot_with_partial_crack():
    sc = exp02.build(); rec = {}; w = sc['world']; p = sc['puppet']
    for _ in range(8):
        step(sc, exp02.chop(sc, rec, sc['log'], 'end_grain', n=1))
        if sc['log'] in w.fracture.cracks: break
    assert sc['log'] in w.fracture.cracks                                   # 덜 갈라진 균열이 있다
    blob = w.save(); rows = []
    def tick(): rows.append(p.row.copy())
    step(sc, exp02.chop(sc, rec, sc['log'], 'end_grain', n=2), on_tick=tick); a = (w.state_hash(), dict(w.fracture.cracks).keys())
    w2 = World.restore(blob, 4)
    for r in rows: w2.control_tick(r[None])
    assert w2.state_hash() == a[0] and w2.fracture.cracks.keys() == a[1]


def test_exp02_square_blade_after_wrist_turn():
    """C 대용이 날을 보고 손목을 돌려 날을 세계 y에 맞춘다(A129). 기준(돌리기 전에 적음): 손을 세로축으로 60° 돌려 날이 y에서 50° 넘게
    벗어난 뒤 square_blade 한 번이면 날이 y에서 8° 안(손 자세 추종 오차 몫)이고 도끼를 쥐고 있다."""
    from origo.i_interface.puppet import qmul, axis_angle
    sc = exp02.build(); w, p = sc['world'], sc['puppet']
    def off():
        e = exp02.blade(w, sc['axe'])[1]; return abs(np.degrees(np.arctan2(e[1], e[0]) % np.pi - np.pi / 2))
    x, q, _ = p.hand_pose(1); step(sc, p.goto(1, x, q=qmul(axis_angle((0, 0, 1), np.radians(60)), q), T=0.6)); step(sc, p.wait(0.3))
    assert off() > 50, off()
    step(sc, exp02.square_blade(sc)); step(sc, p.wait(0.3))
    assert off() < 8 and p.held(1) == w.objects[sc['axe']]['body'], off()
