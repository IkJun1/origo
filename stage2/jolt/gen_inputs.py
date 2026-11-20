"""Jolt 벤치의 입력 파일을 scenes.py에서 만든다(두 엔진과 같은 장면). 공백으로 나눈 숫자 텍스트."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import numpy as np
import manifold3d as m3
from scenes import *

D = os.path.join(os.path.dirname(__file__), 'inputs')


def hull(pts):
    return m3.Manifold.hull_points(np.asarray(pts, float)).to_mesh64().vert_properties[:, :3]


def w(name, rows):
    with open(os.path.join(D, name), 'w') as f:
        for r in rows: f.write(' '.join(repr(float(x)) for x in r) + '\n')


w('fragments.txt', [h + p for h, p in fragments()])
w('pit_walls.txt', [h + p for h, p in pit_walls()])
w('pile.txt', [[0 if k == 'box' else 1, a] + p for k, a, p in pile()])
w('p03_sleeping.txt', [h + p for h, p in p03_sleeping()])
rows = []
for kind, sz, p in p03_awake():
    if kind == 'stone':
        V = hull(stone_points(sz[0], sz[1], 24)); rows.append([0, len(V)] + p + list(V.ravel()))
    elif kind == 'frag': rows.append([1, 3] + p + list(sz))
    else: rows.append([2, 2] + p + list(sz))
w('p03_awake.txt', rows)
xs, H = terrain_grid(); w('terrain.txt', [[TER_N, TER_HALF]] + [list(r) for r in H])
w('agents.txt', [[x, y] for x, y in AGENTS])
for nm, seed, size in [('stone_core', 0, 0.1), ('stone_hammer', 5, 0.07), ('stone_anvil', 9, 0.25), ('stone_cut0', 0, 0.1)]:
    w(nm + '.txt', hull(stone_points(seed, size, 40 if nm == 'stone_cut0' else 30)))
w('consts.txt', [[G, BOX, RHO, MU, INCLINE, BULLET_R, BULLET_V, PLATE_T, DROP_R, DROP_H, STEEL, PIT]])
print('ok', os.listdir(D))
# 질문 6의 조각(MuJoCo·SAPIEN과 같은 stone_points(k, 0.03))
with open(os.path.join(D, 'frag_hulls.txt'), 'w') as f:
    for k in range(40):
        V = hull(stone_points(k, 0.03)); f.write(' '.join(repr(float(x)) for x in [len(V)] + list(V.ravel())) + '\n')
print('frag_hulls ok')
