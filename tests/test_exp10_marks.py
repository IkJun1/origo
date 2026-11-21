"""EXP10 문양(REQUIREMENTS 4절, M02 확장 S04 O01). 기준은 돌리기 전에 적었다:
- 스크립트 제어기가 황토 덩이로 돌판에 긋고(눌러 문지르기) 부싯돌 새기개로 나무판에 그으면, 진한 흔적(α ≥ 0.25)이 각각 8 cm 넘게 남는다.
  도구를 놓치지 않는다. 황토 덩이에서 빠진 질량 = 돌판의 흔적 계정(장부 A).
- 보인다(O01): 개체가 물러서서 본 영상에서 흔적을 지우면 화소가 바뀐다(100화소 넘게).
- 지속된다: 10초 뒤에도 그대로이고, 저장 → 복원 → 계속 실행이 비트 동일하며 흔적이 같다(M02 확장 '저장 → 복원').
- 물성·힘에서 나온다: 같은 황토로 약하게 누르면(1 N, F_MIN 아래) 흔적이 없고, 세게 누를수록 진하다."""
import numpy as np
from wsim.experiments import exp10
from wsim.experiments.exp01 import step
from wsim.w_world.world import World
from wsim.w_world.runner import Runner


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
    step(sc, p.walk_to(-0.25, -0.12, 0.0)); p.look(0.7); step(sc, p.wait(0.1))   # 조금 물러서 고개를 숙여 작업대를 내려다본다(A62)
    r = Runner(w, render=True, sound=False, b_procs=False, fake=None)
    def img():
        for _ in range(8): r.control_tick()
        r.run(0.0); return r.bus.latest(0).astype(int)
    try:
        a = img()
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
