"""EXP10 문양(REQUIREMENTS 4절, M02 S04 O01): 긁거나 안료로 지속되는 표시를 남긴다.
작업대 위에 넓적한 돌판(정적)과 나무판(움직임). 오른손에 황토 덩이, 왼손에 끝이 뾰족한 부싯돌 새기개(손바닥 아래로 끝이 나온다).
스크립트 제어기(B 명령만, L2 누르며 움직이기): 황토 덩이를 돌판에 눌러 y로 두 번 그어 선을 남긴다 → 새기개 끝을 나무판에 눌러 y로 그어 홈을 남긴다.
흔적은 마찰 일·압력·물성(닳음률, 절삭 강도)에서 나오고, 물체 상태라 저장되며 개체 눈에 보인다(m_matter/marks.py)."""
import numpy as np
from ..w_world.world import World
from ..i_interface.puppet import Puppet
from ..i_interface import body_spec as bs
from .common import prism, lowest_point
from .exp01 import step, TOP, BENCH, HOME

SLAB_AT = np.array([0.42, -0.26]); BOARD_AT = np.array([0.42, 0.04])


def build(seed=0, threads=4):
    w = World(seed=seed, threads=threads, air=dict(half=8.0, height=6.0)); k = w.add_agent(*HOME)
    x0, x1, y0, y1 = BENCH
    w.add_object('wood', 'box', [(x1 - x0) / 2, (y1 - y0) / 2, TOP / 2], [(x0 + x1) / 2, (y0 + y1) / 2, TOP / 2], static=True)
    slab = w.add_object('granite', 'box', [0.10, 0.12, 0.01], [*SLAB_AT, TOP + 0.01], static=True)
    board = w.add_object('wood', 'box', [0.08, 0.12, 0.015], [*BOARD_AT, TOP + 0.0155], grain=[0, 1, 0])
    for dx in (-0.0905, 0.0905):                                                   # 나무판이 밀리지 않게 양옆 막이(낮다)
        w.add_object('wood', 'box', [0.01, 0.14, 0.008], [BOARD_AT[0] + dx, BOARD_AT[1], TOP + 0.008], static=True)
    w.add_object('wood', 'box', [0.10, 0.01, 0.008], [BOARD_AT[0], BOARD_AT[1] + 0.1305, TOP + 0.008], static=True)
    w.add_object('wood', 'box', [0.10, 0.01, 0.008], [BOARD_AT[0], BOARD_AT[1] - 0.1305, TOP + 0.008], static=True)
    p = Puppet(w, k)
    x, q, _ = p.hand_pose(1)
    ochre = w.add_object('ochre', 'hull', prism((0.03, 0.025), (0.025, 0.02), 0.035), x + [0, 0, -bs.HAND['half'][2] - 0.002 - 0.035], sleep_allowed=False)
    w.core.grip(k, 1)
    x, q, _ = p.hand_pose(0)
    P = np.array([[0.0, 0.0, 0.0]] + [[0.012 * c, 0.012 * s_, 0.045] for c, s_ in ((1, 1), (1, -1), (-1, 1), (-1, -1))])    # 끝이 아래인 사각뿔
    burin = w.add_object('flint', 'hull', P, x + [0, 0, -bs.HAND['half'][2] - 0.002 - 0.045], sleep_allowed=False)
    w.core.grip(k, 0)
    sc = dict(world=w, puppet=p, k=k, slab=slab, board=board, ochre=ochre, burin=burin)
    step(sc, p.wait(0.8))
    return sc


def stroke(sc, rec, h, tool, surf_top, y0, y1, press=0.015, speed=0.05, passes=2, key='line', executor=True):
    """쥔 도구의 가장 낮은 점을 표면(높이 surf_top) 위 y0에 대고 press만큼 아래 목표(손 강성 × press = 누르는 힘)로 y1까지 긋는다."""
    w, p = sc['world'], sc['puppet']
    x, q, _ = p.hand_pose(h); yield from p.goto(h, [max(x[0], 0.15), x[1], TOP + 0.25], q=q, T=0.8)     # 앞으로 들어 작업대 위로(어깨 바로 옆 위는 닿지 않는다. 도구가 모서리에 걸리지 않게)
    lp = lowest_point(w, tool); x, q, _ = p.hand_pose(h); off = lp - x
    start = np.array([surf_top[0], y0, surf_top[2]])
    x, _, _ = p.hand_pose(h); yield from p.goto(h, [*(start - off)[:2], x[2]], q=q, T=0.8)   # 높이에서 옮기고
    yield from p.goto(h, start + [0, 0, 0.03] - off, q=q, T=0.6)                    # 곧게 내린다
    if executor:                                                          # 긋기는 B 실행기(BM3): 일정 속도로 y0 → y1, 다음 번은 되돌아온다
        from ..b_body import l2 as L2
        tp = p.in_hand(lowest_point(w, tool), h)
        yield from p.l2(L2.PRESS, [*p.to_body(start), *p.dir_body([0, y1 - y0, 0]), L2.K * press, abs(y1 - y0) / speed, passes, *tp, 0, 0, 0, 1], h)
    else:                                                                 # C 대용의 L1 긋기(정답 되먹임 없음: 처음 도구 끝만 읽는다)
        yield from p.goto(h, start + [0, 0, 0.002] - off, q=q, T=0.5)
        for k_ in range(passes):
            a, b = (y0, y1) if k_ % 2 == 0 else (y1, y0); n = int(round(abs(b - a) / speed / 0.01))
            for i in range(n + 1):
                y = a + (b - a) * i / n; tgt = np.array([surf_top[0], y, surf_top[2] - press * min(1.0, (i + 1) / 20 if k_ == 0 else 1.0)])
                p.set_hand(h, tgt - off, [0, (b - a) / abs(b - a) * speed, 0], q); yield
    x, q, _ = p.hand_pose(h); yield from p.goto(h, x + [0, 0, 0.08], q=q, T=0.5)
    rec[key + '_held'] = p.held(h) == w.objects[tool]['body']


def mark_extent(w, obj, kind):
    """그 물체의 흔적(kind) 가운데 진한 것(α ≥ 0.25)의 길이(m)와 선분 수."""
    segs = [s for s in w.marks.segs.get(obj, []) if s['kind'] == kind and s['a'] >= 0.25]
    if not segs: return 0.0, 0
    P = np.array([s['p0'] for s in segs] + [s['p1'] for s in segs]); return float(np.ptp(P[:, 1])), len(segs)


def script(sc, rec):
    """EXP10 전체: 황토로 돌판에 선 긋기 → 새기개로 나무판에 홈 긋기."""
    w = sc['world']
    Vs, _ = w.mesh_world(sc['slab']); top = np.array([SLAB_AT[0], 0, Vs[:, 2].max()])
    yield from stroke(sc, rec, 1, sc['ochre'], top, SLAB_AT[1] - 0.06, SLAB_AT[1] + 0.06, key='ochre')
    rec['ochre_line'] = mark_extent(w, sc['slab'], 'pigment')
    Vb, _ = w.mesh_world(sc['board']); top = np.array([BOARD_AT[0], 0, Vb[:, 2].max()])
    yield from stroke(sc, rec, 0, sc['burin'], top, BOARD_AT[1] - 0.06, BOARD_AT[1] + 0.06, press=0.012, speed=0.04, passes=4, key='burin')
    rec['groove'] = mark_extent(w, sc['board'], 'groove')
