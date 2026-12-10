"""W01: 같은 시드 → 비트 동일한 지형. 충돌(Jolt)·시각(렌더 삼각형)·높이 질의가 같은 양자화 표본을 읽는다(E 등급)."""
import numpy as np
from origo.w_world.world import World
from origo.w_world import terrain
from origo.w_world.runner import package


def test_same_seed_same_terrain_and_seed_changes_it():
    a, b, c = World(seed=3, threads=1), World(seed=3, threads=1), World(seed=4, threads=1)
    assert np.array_equal(a.H, b.H) and not np.array_equal(a.H, c.H)


def test_render_and_collision_read_same_heights():
    w = World(seed=0, threads=1)
    T = package(w)['terrain'].reshape(-1, 3)                       # 렌더가 받는 지형 삼각형(세계 좌표)
    xs = np.linspace(-terrain.HALF, terrain.HALF, terrain.N)
    i = np.rint((T[:, 0] + terrain.HALF) / (xs[1] - xs[0])).astype(int); j = np.rint((T[:, 1] + terrain.HALF) / (xs[1] - xs[0])).astype(int)
    assert np.array_equal(T[:, 2], w.H[j, i])                       # 렌더 꼭짓점 높이 = 높이 격자(같은 값)
    H0 = terrain.generate(0)[1]
    print('양자화 오차 최대', float(np.abs(w.H - H0).max()), 'm')
    assert np.abs(w.H - H0).max() < 1e-3                            # Jolt 높이장 양자화가 1 mm 안


def test_object_rests_on_terrain_height():
    w = World(seed=0, threads=1); x, y = 30.0, -20.0                 # 야영지 밖 굴곡
    o = w.add_object('granite', 'box', [0.1, 0.1, 0.05], [x, y, terrain.height_at(w.H, x, y) + 0.2])
    for _ in range(150): w.control_tick()
    z = w.core.poses64(np.array([w.objects[o]['body']], np.uint32))[0, 2]
    assert abs(z - 0.05 - terrain.height_at(w.H, x, y)) < 0.03          # 경사 위 상자: 중심 높이 ≈ 지형 + 반높이(기울기 몫)
