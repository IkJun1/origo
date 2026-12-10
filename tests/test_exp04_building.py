"""EXP04 건축(REQUIREMENTS 4절)과 그 요구 K03·K04·S04. 기준은 돌리기 전에 적었다:
- S04: 쥔 부싯돌 조각으로 세운 널을 자른다(잘린 토막이 원래와 다른 물체로 생긴다).
- 쌓기(K03): 토막을 받침돌 위에 얹으면 평평히 멈춘다(높이 = 받침 윗면 ±2 mm, 기울기 < 0.05 rad).
- 결합(K04, 감기): 묶은 토막은 내민 끝의 가벼운 돌(0.33 kg)을 버티고(묶음 유지, 높이·기울기 그대로), 무거운 돌(4.6 kg)에서 묶음이 풀려
  무너진다(토막이 받침에서 떨어지거나 0.3 rad 넘게 기운다). 묶지 않은 같은 토막은 가벼운 돌에도 넘어진다(대조).
- 묶음 상한은 끈 물성·감은 수·당긴 힘·지렛대에서 나온다: min(2·n·σ_t·A, 2·n·당긴 힘) × 지렛대.
- W03: 묶음(상한 있는 구속)이 낀 저장 → 복원 → 계속 실행이 비트 동일."""
import numpy as np
import pytest
from origo.experiments import exp04
from origo.experiments.exp01 import TOP
from origo.w_world.world import World
from origo.m_matter import materials

FLOOR = TOP + exp04.SUP_H


@pytest.fixture(scope='module')
def runs():
    out = {}
    for lash_it in (True, False):
        sc = exp04.build(); rec = {}; exp04.step(sc, exp04.script(sc, rec, lash_it=lash_it)); out[lash_it] = (sc, rec)
    return out


def test_exp04_cut_and_stack(runs):
    sc, rec = runs[True]
    assert rec['cut_s'] is not None and rec['cut_piece'] in sc['world'].objects
    z, tilt = rec['beam_placed']; assert abs(z - FLOOR) <= 2e-3 and tilt < 0.05


def test_exp04_lashed_holds_light_fails_heavy(runs):
    sc, rec = runs[True]; w = sc['world']
    b = w.bindings[rec['binding']]; cord = materials.get('fiber')
    A = w.ledger[('object', sc['cord'])] / cord['density'] / 0.16
    assert abs(b['F'] - min(2 * sc['turns'] * cord['tensile_strength'] * A, 2 * sc['turns'] * sc['pull'])) < 1e-6 * b['F']
    L = rec['light']; assert L['binding'] and abs(L['z'] - FLOOR) <= 2e-3 and L['tilt'] < 0.05 and L['stone_z'] > FLOOR
    H = rec['heavy']; assert H['binding'] is False and (H['z'] < FLOOR - 0.02 or H['tilt'] > 0.3)
    w.ledger.check_closed()


def test_exp04_unlashed_falls_with_light(runs):
    sc, rec = runs[False]
    L = rec['light']; assert L['z'] < FLOOR - 0.02 or L['tilt'] > 0.3


def test_w03_restore_with_binding_bitwise():
    w = World(seed=0, threads=2, air=dict(half=8.0, height=6.0))
    a = w.add_object('wood', 'box', [0.1, 0.02, 0.01], [0, 0, 0.011]); b = w.add_object('wood', 'box', [0.02, 0.1, 0.01], [0, 0, 0.0315])
    for _ in range(10): w.control_tick(np.zeros((0, 31), np.float32))
    ba, bb = w.objects[a]['body'], w.objects[b]['body']
    w.core.bind(ba, bb, np.array([0, 0, 0.021]), 50.0, 2.0, 1000)
    w.core.set_velocity(ba, np.array([0.3, 0, 0], np.float32), np.zeros(3, np.float32))
    blob = w.save()
    for _ in range(60): w.control_tick(np.zeros((0, 31), np.float32))
    w2 = World.restore(blob, threads=2)
    for _ in range(60): w2.control_tick(np.zeros((0, 31), np.float32))
    assert w2.state_hash() == w.state_hash()
