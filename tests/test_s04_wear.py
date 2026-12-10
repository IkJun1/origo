"""S04 마모(갈기, A88). 기준은 돌리기 전에 적었다(장부 A, P 마찰·강성 효과 30%):
- 개체가 쥔 둥근 부싯돌(약 5 cm)을 정적 사암 갈판에 약 45 N으로 누르며 앞뒤로 ±5 cm, 1 Hz 문지르면(L2 누르며 움직이기), 덜어 낸 부피 + 모인 부피 = 5e-12 × 10 × 마찰 일(±1%).
  사암도 2e-10 × 1 × 마찰 일만큼 닳는다(±1%). 마찰 일은 모델이 세는 행만(제어 틱 하나에 그 물체가 1e-13 m³ 넘게 닳는 행, DV_TICK. 2026-11-23 성능 때문에 더한 문턱 2e-14). 덜어 낸 질량은 분진으로 가고 장부가 닫힌다.
- 간 쪽에 평평한 면이 생긴다: 물체 좌표에서 간 평면(접촉 법선에 수직) 위에 꼭짓점이 셋 넘게 있다. 정적 갈판 윗면도 형상이 바뀐다(revision).
- 같은 일로 화강암 갈판에 갈면(abrasive 1) 부싯돌이 1/10만큼 닳는다(±1%).
- 문지르지 않고 누르기만 하면 마찰 일이 1 J 밑이고 그만큼만 닳는다."""
import numpy as np
from origo.w_world.world import World
from origo.m_matter.materials import MATERIALS as MAT
from origo.s_solids.wear import DV_TICK


def rub(slab='sandstone', slide=True, seconds=30.0):
    """개체가 오른손에 쥔 부싯돌을 작업대 높이 갈판에 대고 누르며(손 목표를 닿는 높이 1.5 cm 밑, 약 45 N) 앞뒤로 ±5 cm, 1 Hz 문지른다(L2 누르며 움직이기)."""
    from origo.i_interface.puppet import Puppet, run
    from origo.i_interface import body_spec as bs
    from origo.experiments.exp01 import TOP
    w = World(seed=0, threads=2); rng = np.random.default_rng(3); k = w.add_agent(0.0, 0.0, 0.0); p = Puppet(w, k)
    sl = w.add_object(slab, 'box', [0.2, 0.25, TOP / 2], [0.45, -0.2, TOP / 2], static=True)
    P = rng.normal(0, 1, (60, 3)); P /= np.linalg.norm(P, axis=1, keepdims=True); P *= [0.025, 0.022, 0.015]
    x, q, _ = p.hand_pose(1)
    fl = w.add_object('flint', 'hull', P, x + [0, 0, -bs.HAND['half'][2] - 0.002 - 0.015], sleep_allowed=False); w.core.grip(k, 1); fb = w.objects[fl]['body']
    rev0 = w.geom.get(sl)['rev']; acc = {'W': 0.0, 'Wf': 0.0, 'Ws': 0.0}
    def script():
        x, q, _ = p.hand_pose(1); tgt = np.array([0.42, -0.22, 0.0])
        V, _ = w.mesh_world(fl); off = V[:, 2].min() - x[2]
        yield from p.goto(1, [x[0], x[1], TOP + 0.10 - off], q=q, T=1.0)                   # 먼저 들어 올려 갈판 모서리를 피한다
        yield from p.goto(1, [tgt[0], tgt[1], TOP + 0.02 - off], q=q, T=1.0)
        for i in range(int(seconds * 100)):
            dx = 0.05 * np.sin(2 * np.pi * i * 0.01) if slide else 0.0
            p.set_hand(1, [tgt[0] + dx, tgt[1], TOP - 0.015 - off], q_world=q); yield
            for r in (np.concatenate(w.events['pairs']) if w.events['pairs'] else []):
                if {int(r[0]), int(r[1])} == {fb, w.objects[sl]['body']}:
                    acc['W'] += float(r[3])
                    if MAT[slab]['wear'] * 1.0 * r[3] >= DV_TICK: acc['Ws'] += float(r[3])
                    if MAT['flint']['wear'] * MAT[slab]['abrasive'] * r[3] >= DV_TICK: acc['Wf'] += float(r[3])
    run(w, [p], script())
    assert p.held(1) == fb
    w.Wf, w.Ws = acc['Wf'], acc['Ws']
    return w, fl, sl, acc['W'], rev0


def worn(w, o): return w.wear.removed.get(o, 0.0) + (w.wear.acc[o][1] if o in w.wear.acc else 0.0)


def test_grinding_on_sandstone():
    w, fl, sl, W, rev0 = rub()
    assert W > 10.0, W                                                            # 문지른 일(잰 값 약 23 J: 손이 누르는 힘·미끄럼이 어림 45 N·0.2 m/s보다 작다)
    assert abs(worn(w, fl) / (5e-12 * 10 * w.Wf) - 1) <= 0.01 and abs(worn(w, sl) / (2e-10 * 1 * w.Ws) - 1) <= 0.01, (worn(w, fl), w.Wf, W)
    assert w.Wf > 0.8 * W                                                         # 거의 모든 갈기 일이 센다
    V = w.geom.get(fl)['V']; n = w.wear.acc[fl][0] / np.linalg.norm(w.wear.acc[fl][0]); d = V @ n
    assert (d > d.max() - 1e-6).sum() >= 3                                        # 간 면: 물체 좌표에서 간 평면 위의 꼭짓점 셋 넘게(손에 쥔 돌이 조금 기울어 세계 수평은 아니다)
    assert w.geom.get(sl)['rev'] > rev0
    w.ledger.check_closed()


def test_granite_grinds_less_and_pressing_does_not_wear():
    w, fl, _, W, _ = rub('granite'); assert w.Wf > 0.5 * W and abs(worn(w, fl) / (5e-12 * 1 * w.Wf) - 1) <= 0.01, (w.Wf, W)
    w2, fl2, _, W2, _ = rub(slide=False, seconds=5.0); assert worn(w2, fl2) <= 5e-12 * 10 * max(W2, 0.0) + 1e-15 and W2 < 1.0
