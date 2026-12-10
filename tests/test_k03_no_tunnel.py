"""K03·D '통과 0'(위임 결정 A72, EXP06에서 찾음): 가벼운 몸체가 무거운 몸체와 땅 사이에 끼어도 땅을 빠져나가지 않는다. 기준은 돌리기 전에 적었다:
- 1.4 g 씨앗 위에 0.4 kg 나무 그릇·판을 얹고 0~300 N으로 4초 누른다. 씨앗 질량 중심은 끝까지 땅 위다(지형 높이장, 정적 돌판 모두).
- 그릇 무게만 얹었을 때 씨앗의 정지 관통 ≤ 1 mm(D 기준 max(1 mm, 최소 치수 1%)).
- (처음 적은 '질량비 제한이 막아 지킴이는 그릇 무게만이면 0번'은 질량비 제한을 버려 뺐다(A72): 제한 10~30은 EXP02·EXP04를 깨고 100은 끼임을 막지 못했다.
  지금은 지킴이가 땅 밑으로 간 씨앗을 밀어 올리고 그 횟수를 남긴다.)
K03 끼임 가라앉음(A81, 2026-11-23). 기준은 돌리기 전에 적었다(D 기준, 허용치 그대로). 처음 고친 안(모든 10 g 밑 몸체 반복 늘림)은 이 시험을 통과했지만 EXP03·EXP06·EXP11을 바꿔 좁혔다:
- 부품 그릇(볼록 부품 5개)만 돌판·지형에 놓으면 정지 관통 ≤ 1 mm.
- 씨앗(최소 치수 1 cm) 위에 그릇을 떨어뜨리고 0·30 N으로 누르는 동안 순간 관통 ≤ 2.5 mm(최소 치수 25%), 끝 1초의 정지 관통 ≤ 1 mm.
- 1.5 cm 돌(9 g)이 2 kg·9.5 kg 판 밑에 끼어 빠져나가지 못해도 정지 관통 ≤ 1 mm."""
import numpy as np
import pytest
from origo.w_world.world import World
from origo.g_ecology.plants import seed_points
from origo.experiments.common import box_bowl


def squeeze(F, kind='bowl', floor=False):
    w = World(seed=0, threads=2); z0 = 0.0
    if floor: w.add_object('granite', 'box', [0.5, 0.5, 0.05], [0, 0, 0.05], static=True); z0 = 0.1
    sd = w.add_object('seed', 'hull', seed_points((0.005, 0.007, 0.010)), [0, 0, z0 + 0.0055], q=[np.cos(np.pi / 4), np.sin(np.pi / 4), 0, 0])
    if kind == 'bowl': b = w.add_object('wood', 'compound', box_bowl(0.18, 0.09, 0.008)[0], [0.03, 0.02, z0 + 0.03])
    else: b = w.add_object('wood', 'box', [0.09, 0.09, 0.01], [0.03, 0.02, z0 + 0.03])
    bb, sb = w.objects[b]['body'], w.objects[sd]['body']; low = []
    for i in range(400):
        X = w.core.poses64(np.array([bb], np.uint32))[0]; w.core.push(bb, np.array([0, 0, -F], np.float32), X[:3]); w.control_tick()
        if i >= 300: low.append(w.mesh_world(sd)[0][:, 2].min() - z0)
    return w.core.poses64(np.array([sb], np.uint32))[0][2] - z0, -min(low), w.core.ground_rescues


@pytest.mark.parametrize('F', [0.0, 30.0, 100.0, 300.0])
@pytest.mark.parametrize('kind', ['bowl', 'plate'])
def test_light_body_squeezed_stays_above_terrain(F, kind):
    z, _, _ = squeeze(F, kind)
    assert z > 0, z


def test_static_slab_and_resting_penetration():
    assert squeeze(100.0, floor=True)[0] > 0
    z, pen, rescues = squeeze(0.0)
    assert pen <= 1e-3 + 1e-6, (pen, rescues)


def settle_pen(w, o, z0, n=400, push=None):
    pens = []
    for _ in range(n):
        if push: push()
        w.control_tick(); pens.append(-(w.mesh_world(o)[0][:, 2].min() - z0))
    return max(pens), max(pens[-100:])


def test_compound_bowl_rests_without_sinking():
    for floor in (True, False):
        w = World(seed=0, threads=2); z0 = 0.1 if floor else 0.0
        if floor: w.add_object('granite', 'box', [0.5, 0.5, 0.05], [0, 0, 0.05], static=True)
        b = w.add_object('wood', 'compound', box_bowl(0.18, 0.09, 0.008)[0], [0.03, 0.02, z0 + 0.03])
        assert settle_pen(w, b, z0)[1] <= 1e-3, floor


@pytest.mark.parametrize('F', [0.0, 30.0])
def test_seed_under_bowl_within_d_limits(F):
    w = World(seed=0, threads=2); z0 = 0.1
    w.add_object('granite', 'box', [0.5, 0.5, 0.05], [0, 0, 0.05], static=True)
    sd = w.add_object('seed', 'hull', seed_points((0.005, 0.007, 0.010)), [0, 0, z0 + 0.0055], q=[np.cos(np.pi / 4), np.sin(np.pi / 4), 0, 0])
    b = w.add_object('wood', 'compound', box_bowl(0.18, 0.09, 0.008)[0], [0.03, 0.02, z0 + 0.03]); bb = w.objects[b]['body']
    def push(): X = w.core.poses64(np.array([bb], np.uint32))[0]; w.core.push(bb, np.array([0, 0, -F], np.float32), X[:3])
    mx, rest = settle_pen(w, sd, z0, push=push)
    assert mx <= 2.5e-3 + 1e-6 and rest <= 1e-3, (mx, rest)


@pytest.mark.parametrize('plate', [[0.1, 0.1, 0.01], [0.15, 0.15, 0.02]])
def test_pinned_light_stone_under_heavy_plate(plate):
    for floor in (True, False):
        w = World(seed=0, threads=2); z0 = 0.1 if floor else 0.0
        if floor: w.add_object('granite', 'box', [0.5, 0.5, 0.05], [0, 0, 0.05], static=True)
        st = w.add_object('granite', 'box', [0.0075] * 3, [0, 0, z0 + 0.008])
        w.add_object('granite', 'box', plate, [0.0, 0.0, z0 + 0.015 + plate[2] + 0.002])
        assert settle_pen(w, st, z0)[1] <= 1e-3, (plate, floor)
