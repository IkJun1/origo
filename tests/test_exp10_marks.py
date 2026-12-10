"""EXP10 문양(REQUIREMENTS 4절, M02 확장 S04 O01). 기준은 돌리기 전에 적었다:
- 스크립트 제어기가 황토 덩이로 돌판에 긋고(눌러 문지르기) 부싯돌 새기개로 나무판에 그으면, 진한 흔적(α ≥ 0.25)이 각각 8 cm 넘게 남는다.
  도구를 놓치지 않는다. 황토 덩이에서 빠진 질량 = 돌판의 흔적 계정(장부 A).
- 보인다(O01): 개체가 두 손을 옆으로 내리고 물러서서 돌판 쪽을 보면(사람 사양의 오목 눈, 0.3 rad), 흔적을 지울 때 화소가 바뀐다(100화소 넘게).
  같은 장면을 두 번 그린 차이는 10화소 이하다(A122에서 더함: 넓은 눈으로 재던 때는 혼자 돌던 팔이 두 영상 사이에 움직여 2,000화소 넘게 바뀌었고,
  흔적 자체는 넓은 눈에서 수십 화소라 이 시험이 팔 움직임으로 통과하고 있었다).
- 지속된다: 10초 뒤에도 그대로이고, 저장 → 복원 → 계속 실행이 비트 동일하며 흔적이 같다(M02 확장 '저장 → 복원').
- 물성·힘에서 나온다: 같은 황토로 약하게 누르면(1 N, F_MIN 아래) 흔적이 없고, 세게 누를수록 진하다."""
import numpy as np
from origo.experiments import exp10
from origo.experiments.exp01 import step
from origo.w_world.world import World
from origo.w_world.runner import Runner


def run_script():
    sc = exp10.build(); rec = {}; step(sc, exp10.script(sc, rec)); return sc, rec


def test_exp10_lines_ledger_and_persistence():
    sc, rec = run_script(); w = sc['world']
    assert rec['ochre_held'] and rec['burin_held']
    assert rec['ochre_line'][0] > 0.08 and rec['groove'][0] > 0.08, rec
    m_mark = w.ledger[('mark', sc['slab'])]; assert m_mark > 0
    w.ledger.check_closed()
    before = {k: [(s['p0'].tolist(), s['a']) for s in v] for k, v in w.marks.segs.items()}
    step(sc, sc['puppet'].wait(10.0))
    assert {k: [(s['p0'].tolist(), s['a']) for s in v] for k, v in w.marks.segs.items()} == before
    blob = w.save(); step(sc, sc['puppet'].wait(1.0)); a = w.state_hash()
    w2 = World.restore(blob, 4)
    for _ in range(100): w2.control_tick(sc['puppet'].row[None])
    assert w2.state_hash() == a and {k: [(s['p0'].tolist(), s['a']) for s in v] for k, v in w2.marks.segs.items()} == before


def test_exp10_marks_are_visible():
    sc, rec = run_script(); w = sc['world']; p = sc['puppet']
    def lower():                                                             # 두 손을 몸 옆으로 내린다(돌판 위에 들려 있으면 시야를 가린다)
        for h, y in ((0, 0.3), (1, -0.3)):
            _, q, _ = p.hand_pose(h); yield from p.goto(h, p.torso()[0] + [0.05, y, -0.15], q=q, T=0.6)
    step(sc, lower()); step(sc, p.walk_to(-0.25, -0.12, -0.2)); p.look(0.9); step(sc, p.wait(0.3))   # 조금 물러서 돌판 쪽으로 돌아 고개를 숙인다(A62)
    r = Runner(w, render=True, sound=False, b_procs=False, fake=None, b_body=dict(spec='human'))
    def img():                                                               # 왼 오목 눈(카메라 2, 사람 사양 B BD2)
        for _ in range(8): r.control_tick()
        r.run(0.0); return r.bus.img[int(np.argmax(r.bus.img_tick[:, 2])), 2].astype(int)
    try:
        a = img(); a2 = img()
        assert (np.abs(a - a2).max(-1) > 12).sum() <= 10, (np.abs(a - a2).max(-1) > 12).sum()
        for o in list(w.marks.segs): w.marks.drop(o)
        r.mesh_changed(); b = img()
        assert (np.abs(a - b).max(-1) > 12).sum() > 100, (np.abs(a - b).max(-1) > 12).sum()
    finally:
        r.close()


def test_pigment_needs_pressure_and_darkens_with_force():
    def rub(F):
        w = World(seed=0, threads=2)
        slab = w.add_object('granite', 'box', [0.1, 0.1, 0.01], [0, 0, 0.01], static=True)
        o = w.add_object('ochre', 'box', [0.01, 0.01, 0.01], [0, -0.05, 0.0305], sleep_allowed=False); b = w.objects[o]['body']
        for i in range(100):                                                    # 1초: F로 누르며 y로 10 cm 끈다(자세는 잡는다)
            X = w.core.poses64(np.array([b], np.uint32))[0]; w.core.set_velocity(b, np.array([0, 0.1, X[9]], np.float32), np.zeros(3, np.float32))
            w.core.push(b, np.array([0, 0, -F], np.float32), X[:3]); w.control_tick()
        segs = w.marks.segs.get(slab, []); return max([s['a'] for s in segs], default=0.0), w.ledger[('mark', slab)] if ('mark', slab) in w.ledger.index else 0.0
    a1, m1 = rub(0.5); a2, m2 = rub(10.0); a3, m3 = rub(40.0)
    assert a1 == 0.0 and m1 == 0.0
    assert 0 < m2 < m3 and a2 <= a3 and a3 > 0
