"""EXP11 묶기(REQUIREMENTS 4절, S05 K04 S04). 기준은 돌리기 전에 적었다:
- S05 상한: 묶음 상한 = min(2·감은 수·σ_t·끈 단면, 2·감은 수·당긴 힘)(A47). 그 0.7배 힘으로 1초 밀면 버티고, 1.5배면 풀린다.
  당긴 힘이 상한을 정하면 끈이 미끄러져 풀리고(끈 한 덩이, 질량 그대로), 가닥 강도가 정하면 끈이 끊어진다(두 토막). 장부가 닫힌다(A).
- 묶인 도구: 자루를 쥐면 날·끈도 쥔 무리가 되어 몸과 부딪치지 않고, 들고 걸어도 날아가지 않는다(자르기 끝까지 날이 손에서 30 cm 안).
  (처음에는 날 속도 2 m/s 이하로 적었다. 걷기 시작에 손 목표가 한 번에 바뀌어 손이 정상적으로 2 m/s 넘게 움직여서, 뜻한 '튀어 날아가지 않음'을 거리로 고쳤다.)
- EXP11: 스크립트 제어기가 날을 자루에 묶고(감기) → 자루를 쥐어 묶인 날로 널을 자르고(S04, 그동안 묶음·쥐기 유지) →
  날을 돌에 밀어 상한을 넘기면 묶음이 풀려 날이 자루에서 떨어진다: 자루 좌표에서 본 날 중심이 밀기 전보다 1 cm 넘게 움직인다.
  장부 닫힘, NaN 0. (처음 기준 '날과 자루 가장 가까운 꼭짓점 > 1 cm'는 묶인 채로도 2.16 cm라 아무것도 보지 못해 바꿨다, A132.
  묶인 도구를 쥐어 10 cm 들고 1초 기다리면 같은 이동이 1 cm 안이어야 기준이 묶임과 풀림을 가른다.)
- 저장 → 복원(묶음·쥔 도구 포함) → 계속 실행이 비트 동일.
- 놓인 묶인 도구(A113): 쥐어 25 cm 든 묶인 도구를 놓으면 묶음의 어느 몸체도 2초 동안 20 rad/s를 넘게 돌지 않는다
  (고치기 전: 끈(긴 축 관성 3e-9)이 Jolt 각속도 상한 47 rad/s로 돌았고, EXP11 자르기 끝에 놓친 도구가 14 m/s로 튀어 73 m 날아갔다)."""
import numpy as np
import pytest
from origo.experiments import exp11, exp01
from origo.experiments.exp01 import step
from origo.w_world.world import World
from origo.m_matter import materials


def lashed(**kw):
    sc = exp11.build(**kw); rec = {}; p = sc['puppet']
    step(sc, exp01.route(p, (exp01.BENCH[0] - 0.22, exp11.HANDLE_AT[1] + 0.22, 0.0)))
    step(sc, exp11.lash(sc, rec)); assert rec['binding'] is not None
    return sc, rec


def push(sc, F, seconds):
    """날을 −x(자루 쪽)로 F(N)만큼 민다(물리 스텝마다 힘, 날 가운데에). 자루가 정적이라 힘이 모두 묶음을 지난다."""
    w = sc['world']; b = w.objects[sc['blade']]['body']; p = sc['puppet']
    for _ in range(int(round(seconds / 0.01))):
        x = w.mesh_world(sc['blade'])[0].mean(0)                         # 날 가운데(몸체 원점은 날에서 멀다)
        w.core.push(b, np.array([-F, 0, 0], np.float32), x); w.control_tick(p.apply()[None])


def hold_tool(sc, rec):
    """자루를 쥐고 5 cm 든다(가벼운 도구에 큰 힘을 걸려면 손이 받쳐야 한다: 작업대 위 자루만으로는 접촉이 버티지 못한다)."""
    p = sc['puppet']; step(sc, exp11.grip_handle(sc, rec)); assert rec['picked']
    x, q, _ = p.hand_pose(1); step(sc, p.goto(1, x + [0, 0, 0.05], q=q, T=0.5))


@pytest.mark.parametrize('cord, turns, pull, mode', [((0.003, 0.16), 3, 30.0, 'loosen'), ((0.002, 0.16), 1, 100.0, 'break')])   # 두 경우 모두 1.5배가 쥐기 상한(300 N) 밑
def test_s05_binding_limit_and_release_mode(cord, turns, pull, mode):
    sc, rec = lashed(cord=cord, pull=pull, turns=turns, static_handle=True); w = sc['world']; g = w.bindings[rec['binding']]   # 손 쥐기 상한(300 N)과 섞이지 않게
    A = cord[0] ** 2; sig = materials.get('fiber')['tensile_strength']
    assert abs(g['F'] / min(2 * turns * sig * A, 2 * turns * pull) - 1) <= 1e-3 and g['mode'] == mode     # 끈 단면은 장부 부피 / 길이
    n_fiber = sum(v['material'] == 'fiber' for v in w.objects.values() if v['body'] is not None); m0 = w.ledger.total()
    push(sc, 0.7 * g['F'], 1.0); assert w.binding_alive(rec['binding'])
    push(sc, 1.5 * g['F'], 0.5); assert not w.binding_alive(rec['binding'])
    step(sc, sc['puppet'].wait(0.5))
    fibers = [o for o, v in w.objects.items() if v['material'] == 'fiber' and v['body'] is not None]
    if mode == 'loosen': assert len(fibers) == n_fiber and abs(w.ledger[('object', sc['cord'])] - materials.get('fiber')['density'] * cord[0] ** 2 * cord[1]) <= 1e-6
    else: assert len(fibers) == n_fiber + 1
    w.ledger.check_closed(); w.water.check(); assert abs(w.ledger.total() - m0) <= 1e-9 * abs(m0)


def test_exp11_haft_cut_and_overload():
    sc = exp11.build(); rec = {}; w = sc['world']; far = [0.0]
    def tick():
        if 'bound_before_cut' in rec and rec.get('cut_s') is None:      # 자루를 쥔 뒤 자르기 끝까지 날(가운데)이 손에서 멀어지지 않는다
            far[0] = max(far[0], float(np.linalg.norm(w.mesh_world(sc['blade'])[0].mean(0) - sc['puppet'].hand_pose(1)[0])))
    step(sc, exp11.script(sc, rec), on_tick=tick)
    assert rec['binding'] is not None and rec['bound_before_cut']
    assert rec['cut_s'] is not None and rec['bound_after_cut'] and rec['held_after_cut']       # 묶인 날로 잘랐고 그동안 묶음·쥐기 유지
    assert len(exp01.wood_pieces(w)) >= 3                                                      # 널 두 토막 + 자루
    assert rec['overload_released'] and rec['mode'] == 'loosen' and rec['blade_shift'] > 0.01  # 과하중에 풀려 날이 떨어졌다
    assert far[0] < 0.30, far[0]
    w.ledger.check_closed(); w.check_state((w.core.poses64(np.array(w.core.ids(), np.uint32)),))


def test_exp11_snapshot_with_held_bound_tool():
    sc, rec = lashed(); w = sc['world']; p = sc['puppet']
    r0 = exp11.blade_in_handle(w, sc); step(sc, exp11.grip_handle(sc, rec)); assert rec['picked']
    x, q, _ = p.hand_pose(1); step(sc, p.goto(1, x + [0, 0, 0.1], q=q, T=0.5))
    blob = w.save(); step(sc, p.wait(1.0)); a = w.state_hash()
    assert np.linalg.norm(exp11.blade_in_handle(w, sc) - r0) < 0.01                  # 묶인 날은 자루 안에서 1 cm 넘게 움직이지 않는다(blade_shift 기준의 반대쪽, A132)
    w2 = World.restore(blob, 4)
    for _ in range(100): w2.control_tick(p.row[None])
    assert w2.state_hash() == a


def test_a113_released_bound_tool_does_not_spin_up():
    sc, rec = lashed(); w = sc['world']; p = sc['puppet']
    step(sc, exp11.grip_handle(sc, rec)); assert rec['picked']
    x, q, _ = p.hand_pose(1); step(sc, p.goto(1, x + [0, 0, 0.25], q=q, T=0.8)); step(sc, p.wait(0.5))
    ids = np.array([w.objects[sc[n]]['body'] for n in ('blade', 'handle', 'cord')], np.uint32); wmax = np.zeros(3)
    p.release(1)
    def tick(): wmax[:] = np.maximum(wmax, np.linalg.norm(w.core.poses64(ids)[:, 10:13], axis=1))
    step(sc, p.wait(2.0), on_tick=tick)
    assert w.binding_alive(rec['binding']) and wmax.max() <= 20.0, wmax
