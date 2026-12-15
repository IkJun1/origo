"""먹을 것의 색이 눈에 보인다(A162, human-mind 후속 11-1). 기준은 돌리기 전에 적었다:
- 기본 눈(128², 1.2 rad)으로 땅 위 날고기 조각(12 × 8 × 6 cm)을 0.55 m·1.0 m 앞에 두고 고개 숙임 0.9로 보면, 고기 겉 화소(고기가 없을 때와 다른 화소 가운데
  그림자가 아닌 것) 평균 색과 둘레 땅 평균 색의 거리가 15(8비트, test_b12 사람 구별과 같은 문턱) 이상이고, 9 × 9 중앙값과 한 채널이라도 20 넘게 다른
  고기 겉 화소가 절반 이상이다. 고치기 전(재료 색을 선형으로 바꾸지 않고 고기 색 (0.52, 0.42, 0.32))에는 거리 10~13, 검출 0 %였다.
- 동물(산 것·사체)은 털빛(hide 색)이고, 같은 재료로 잘라 낸 조각처럼 동물이 아닌 고기는 날고기 색이다."""
import numpy as np
from scipy.ndimage import median_filter, binary_dilation
from origo.w_world.world import World
from origo.m_matter import materials


def shot(d, meat):
    from origo.w_world.runner import Runner
    w = World(seed=0, threads=2); w.add_agent(0, 0, 0)
    for _ in range(50): w.control_tick()
    if meat: x = d + 0.25; w.add_object('flesh', 'box', [0.06, 0.04, 0.03], [x, 0.0, w.ground(x, 0.0) + 0.035])
    for _ in range(30): w.control_tick()
    w.gaze[0] = 0.9
    r = Runner(w, render=True, sound=False, b_procs=False, fake=None)
    try:
        for _ in range(20): r.control_tick()
        r.run(0.0); return r.bus.latest(0).astype(float)
    finally:
        r.close()


def test_raw_meat_visible_on_ground():
    for d in (0.55, 1.0):
        a, b = shot(d, True), shot(d, False)
        diff = np.abs(a - b).max(-1) > 6; m = diff & ~(a.sum(-1) < b.sum(-1) - 20)
        ring = binary_dilation(diff, iterations=4) & ~binary_dilation(diff, iterations=1)
        assert m.sum() >= 10, (d, int(m.sum()))
        dist = np.linalg.norm(a[m].mean(0) - a[ring].mean(0))
        med = np.stack([median_filter(a[..., c], 9) for c in range(3)], -1); found = ((np.abs(a - med).max(-1) > 20) & m).sum() / m.sum()
        assert dist >= 15 and found >= 0.5, (d, dist, found)


def test_animals_wear_fur_cut_meat_is_red():
    w = World(seed=0, threads=2)
    o = w.animals.add('deer', [5.0, 0.0, w.ground(5.0, 0.0)])
    piece = w.add_object('flesh', 'box', [0.06, 0.04, 0.03], [3.0, 0.0, w.ground(3.0, 0.0) + 0.04])
    for _ in range(600): w.control_tick()
    assert np.allclose(w.fire.colors[o], materials.get('hide')['color'], atol=0.02), w.fire.colors[o]
    assert np.allclose(w.fire.colors.get(piece, materials.get('flesh')['color']), materials.get('flesh')['color'], atol=0.02)
