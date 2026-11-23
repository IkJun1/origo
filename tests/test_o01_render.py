"""O01·O04·E: 렌더 프로세스는 물리가 쓴 자세를 그대로 그리고(단정밀도 비트 일치), 낡은 revision을 그리지 않고, 형상이 바뀐 뒤 영상도 바뀐다.
개체 눈의 왼쪽(+y)에 둔 물체는 영상 왼쪽에 보인다(좌우 반전 없음, LESSONS_LEARNED 1절)."""
import numpy as np
from wsim.w_world.world import World
from wsim.w_world.runner import Runner
from wsim.o_optics.bus import E_BAD, E_CHECKED, RENDERED, WRITTEN, RENDER_GROUP
from wsim.m_matter.geometry import cut_convex


def red_mask(img):
    f = img.astype(float); return (f[..., 0] - f[..., 1] > 30) & (f[..., 0] - f[..., 2] > 40)   # 황토색


def frame(r, n=4):
    for _ in range(n): r.control_tick()
    r.run(0.0)                                                 # 마지막 프레임 렌더까지 기다린다
    return r.bus.latest(0).copy()


def test_render_left_right_shape_change_and_E():
    w = World(seed=0, threads=2); w.add_agent(0, 0, 0)              # 앞 = +x, 왼쪽 = +y
    box = w.add_object('ochre', 'box', [0.15, 0.15, 0.4], [3.0, 1.0, 0.41]); w.ledger.open(('dust', 0))
    for _ in range(80): w.control_tick()
    r = Runner(w, render=True, sound=False, b_procs=False, fake=None, e_every=1)
    try:
        img = frame(r, 8); m = red_mask(img)
        assert m.sum() > 50
        cols = np.nonzero(m)[1]; assert cols.mean() < img.shape[1] / 2      # 왼쪽 물체 → 영상 왼쪽
        b = w.objects[box]['body']; g = w.geom.get(box)
        V, F = cut_convex(g['V'], g['F'], [0, 0, 1], 0.0)                     # 위 절반을 잘라 낸다
        w.geom.edit(box, V, F, w.core, w.ledger, b, ("dust", 0)); w.changed.add(b); r.mesh_changed()
        img2 = frame(r, 8); m2 = red_mask(img2)
        assert 0 < m2.sum() < 0.8 * m.sum()                                  # 형상이 바뀐 뒤 영상도 바뀐다
        assert r.bus.ctr[E_CHECKED] >= 4 and r.bus.ctr[E_BAD] == 0          # 16 제어 틱 = 프레임 5장
        assert r.bus.ctr[RENDERED] == r.bus.ctr[WRITTEN] and r.bus.img_tick[:, 0].max() == r.bus.ctr[WRITTEN]
        assert r.bus.ctr[RENDER_GROUP] == 1                                  # 카메라 묶음 렌더가 첫 판 비교(하나씩 그린 것과 비트 같음)를 통과해 쓰인다(A78)
    finally:
        r.close()


def test_render_many_frames_with_tiles(small_world):
    r = Runner(small_world, render=True, sound=False, b_procs=True, fake=None, e_every=3)
    try:
        r.run(3.0)
        assert r.bus.ctr[E_BAD] == 0 and r.bus.ctr[E_CHECKED] > 10
        assert r.bus.img.std() > 5                                           # 무언가를 그렸다
    finally:
        r.close()
