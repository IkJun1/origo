"""EXP07 수렵(REQUIREMENTS 4절, G03 K03 S04). 기준은 돌리기 전에 적었다:
- G03 이동: 혼자 둔 산토끼는 집 둘레(반경 1.5 m + 30 cm) 안에서 걷기 속도(0.5 m/s × 1.3) 안으로 돌아다니고, 한 제어 틱에 최고 속도 × 1.5 × 10 ms보다
  멀리 가지 않는다(순간이동 없음). 기울지 않는다.
- G03 달아나기: 개체가 다가오면(도망 거리 안) 멀어지고 걷기보다 빨리 달린다.
- G03 에너지: 먹이가 없으면(풀 뜯기 0 W) 저장 에너지가 기초 대사(3.4·m^0.75 W) 이상으로 줄고, 다 쓰면 굶어 죽는다.
- 부상: 같은 무게의 돌을 더 높이서 떨어뜨리면 더 다친다(둔기). 치사 에너지 넘게 맞으면 죽고, 사체는 기울 수 있는 보통 물체로 남는다.
  끝이 뾰족한 돌을 누르면 가죽을 뚫고(관통 > 2 mm) 피를 흘려, 더 맞지 않아도 시간이 지나 죽는다.
  뾰족한 무거운 돌이 둔기 치사 에너지(E > blunt_lethal × 질량)로 맞으면 가죽을 뚫어도 둔기 몫(E/(blunt_lethal × 질량))만큼은 다쳐 맞은 뒤
  0.3초 안에 죽는다(후속 15: 날이면 날만 세어 35~60 J 부싯돌에 산토끼가 달아났다).
  산 동물 몸은 충돌 자르기(S04)로 갈라지지 않는다: 16 m/s 0.35 kg 부싯돌(자연 채우기 꼴, 고치기 전 둘로 갈랐던 시드 2)에 맞아 죽어도 살 조각은 하나다(A169).
- K03 던지기: 놓은 뒤 0.25초 동안 돌의 위치가 놓을 때 상태의 포물선과 이동 거리의 10% 안에서 같다.
- EXP07: 스크립트 제어기가 돌을 던져 8번 안에 죽이고, 칼로 사체를 둘 이상으로 자른다. 장부 닫힘.
- 저장 → 복원 → 계속 실행(살아 움직이는 동물)이 비트 동일."""
import numpy as np
from origo.w_world.world import World
from origo.experiments import exp07
from origo.experiments.exp01 import step
from origo.experiments.common import throw
from origo.g_ecology.animals import SPECIES
from origo.i_interface.puppet import Puppet
from origo.i_interface import body_spec as bs


def hare_world(pos=(3.0, 0.0)):
    w = World(seed=0, threads=2); o = w.animals.add('hare', [*pos, 0.0]); return w, o


def track(w, o, n):
    b = w.objects[o]['body']; P = []
    for _ in range(n): w.control_tick(); P.append(w.core.poses64(np.array([b], np.uint32))[0].copy())
    return np.array(P)


def test_g03_wanders_without_teleport():
    w, o = hare_world(); P = track(w, o, 3000); sp = SPECIES['hare']
    assert np.linalg.norm(P[:, :2] - [3.0, 0.0], axis=1).max() <= sp['home_r'] + 0.3
    assert np.linalg.norm(P[:, 7:9], axis=1).max() <= sp['walk'] * 1.3
    assert np.linalg.norm(np.diff(P[:, :2], axis=0), axis=1).max() <= sp['vmax'] * 1.5 * 0.01
    assert np.abs(P[:, 4:6]).max() < 1e-6                                          # 기울지 않는다(x·y 회전 0)


def test_g03_flees_from_approaching_agent():
    w, o = hare_world((1.5, 0.0)); k = w.add_agent(-1.0, 0.0, 0.0); p = Puppet(w, k); sc = dict(world=w, puppet=p)
    b = w.objects[o]['body']; d0 = np.linalg.norm(w.core.poses64(np.array([b], np.uint32))[0, :2] - p.torso()[0][:2]); vmax = [0.0]
    def tick(): vmax[0] = max(vmax[0], float(np.linalg.norm(w.core.poses64(np.array([b], np.uint32))[0, 7:9])))
    step(sc, p.walk_to(0.9, 0.0, 0.0, vmax=0.6), on_tick=tick)
    d1 = np.linalg.norm(w.core.poses64(np.array([b], np.uint32))[0, :2] - p.torso()[0][:2])
    assert w.animals.a[o]['mode'] == 'flee' or d1 > SPECIES['hare']['flee_r']
    assert vmax[0] > SPECIES['hare']['walk'] * 1.5 and d1 > 0.5


def test_g03_energy_budget_and_starvation():
    w, o = hare_world(); st = w.animals.a[o]; m = w.ledger[('object', o)]
    old = SPECIES['hare']['graze_W']; SPECIES['hare']['graze_W'] = 0.0
    try:
        e0 = st['energy']; track(w, o, 1000)
        assert e0 - st['energy'] >= 3.4 * m ** 0.75 * 10.0 * 0.999
        st['energy'] = 20.0; track(w, o, 500)                                  # 기초 대사 약 7 W: 3초면 다 쓴다
        assert not st['alive'] and st['cause'] == 'starved'
    finally:
        SPECIES['hare']['graze_W'] = old


def drop(h, mass_box=0.05, shape='box'):
    w, o = hare_world(); b = w.objects[o]['body']; track(w, o, 20)
    x = w.core.poses64(np.array([b], np.uint32))[0, :3]
    if shape == 'box': st = w.add_object('granite', 'box', [mass_box] * 3, [x[0], x[1], 0.10 + mass_box + h], sleep_allowed=False)
    else:
        P = np.array([[0.0, 0.0, 0.0]] + [[0.012 * c, 0.012 * s_, 0.045] for c, s_ in ((1, 1), (1, -1), (-1, 1), (-1, -1))])
        st = w.add_object('flint', 'hull', P, [x[0], x[1], 0.10 + h + 0.001], sleep_allowed=False)
    track(w, o, 60); return w, o, st


def test_injury_blunt_scales_and_kills_sharp_bleeds():
    w1, o1, _ = drop(0.05); w2, o2, _ = drop(0.3)
    a1, a2 = w1.animals.a[o1], w2.animals.a[o2]
    assert 0 < a1['damage'] < a2['damage']
    w3, o3, _ = drop(1.5, mass_box=0.07)                                           # 약 7 kg 돌 1.5 m: 치사 에너지 넘음
    a3 = w3.animals.a[o3]; assert not a3['alive']
    assert w3.objects[o3]['body'] is not None and w3.objects[o3]['material'] == 'flesh'          # 사체가 물체로 남는다
    w4, o4, st = drop(0.2, shape='point'); a4 = w4.animals.a[o4]
    assert any(e[2] == 'sharp' and e[4] > 2e-3 for e in w4.animals.log), w4.animals.log
    assert a4['bleed'] > 0
    t = 0
    while a4['alive'] and t < 120: track(w4, o4, 100); t += 1
    assert not a4['alive'] and a4['cause'] == 'wounds'


def test_heavy_point_hit_counts_blunt_energy():
    w, o = hare_world(); b = w.objects[o]['body']; track(w, o, 20)
    x = w.core.poses64(np.array([b], np.uint32))[0, :3]
    P = np.array([[0.0, 0.0, 0.0]] + [[0.036 * c, 0.036 * s_, 0.135] for c, s_ in ((1, 1), (1, -1), (-1, 1), (-1, -1))])   # drop()의 끝 돌 × 3(약 0.6 kg)
    st = w.add_object('flint', 'hull', P, [x[0], x[1], 0.12], sleep_allowed=False)
    w.core.set_velocity(w.objects[st]['body'], np.array([0.0, 0.0, -10.0]), np.zeros(3))
    track(w, o, 30); a = w.animals.a[o]; m = w.ledger[('object', o)]
    hit = [e for e in w.animals.log if e[1] == o]
    assert hit and hit[0][4] > 2e-3 and hit[0][3] > 4.0 * m, hit                    # 뚫었고 둔기 치사 에너지를 넘었다
    assert hit[0][5] >= hit[0][3] / (4.0 * m) - 1e-9 and not a['alive'], (hit, a)


def test_live_animal_not_cut_by_hit():
    from scipy.spatial import ConvexHull
    from origo.m_matter import materials
    w, o = hare_world(); b = w.objects[o]['body']; track(w, o, 20)
    x = w.core.poses64(np.array([b], np.uint32))[0, :3]; rng = np.random.default_rng(2)
    pts = rng.normal(0, 0.03, (16, 3)) * [1, rng.uniform(0.6, 1), rng.uniform(0.4, 0.8)]
    pts *= (0.35 / (ConvexHull(pts).volume * materials.get('flint')['density'])) ** (1 / 3)
    st = w.add_object('flint', 'hull', pts, [x[0] - 0.4, x[1], x[2] + 0.02], q=rng.normal(size=4))
    w.core.set_velocity(w.objects[st]['body'], np.array([16.0, 0, 0], np.float32), np.zeros(3, np.float32))
    track(w, o, 30)
    assert not w.animals.a[o]['alive']
    assert sum(v['material'] == 'flesh' and v['body'] is not None for v in w.objects.values()) == 1


def test_k03_thrown_stone_is_ballistic():
    w = World(0, 2); k = w.add_agent(0, 0, 0); p = Puppet(w, k); x, q, _ = p.hand_pose(1); sc = dict(world=w, puppet=p)
    st = w.add_object('granite', 'box', [0.03, 0.03, 0.025], x + [0, 0, -bs.HAND['half'][2] - 0.027], sleep_allowed=False); w.core.grip(k, 1)
    step(sc, p.wait(0.5)); b = w.objects[st]['body']; rel = []
    def tick():
        if p.held(1) is None and not rel: rel.append((w.clock.tick, w.core.poses64(np.array([b], np.uint32))[0].copy()))
    X = w.core.poses64(np.array([b], np.uint32))[0, :3]
    step(sc, throw(p, 1, X, np.array([0.38, X[1], 1.15]), np.array([2.0, X[1], 0.0]), speed=6.0, run=0.25), on_tick=tick)
    t0, X0 = rel[0]
    # 놓은 뒤 0.25초 위치(이미 지났으면 다시 돌리지 않고, 놓은 뒤를 따로 굴린다)
    w2 = World(0, 2); s2 = w2.add_object('granite', 'box', [0.03, 0.03, 0.025], X0[:3], q=X0[3:7], sleep_allowed=False)
    w2.core.set_velocity(w2.objects[s2]['body'], X0[7:10].astype(np.float32), X0[10:13].astype(np.float32))
    for _ in range(25): w2.control_tick()
    Y = w2.core.poses64(np.array([w2.objects[s2]['body']], np.uint32))[0, :3]; t = 0.25
    ana = X0[:3] + X0[7:10] * t + np.array([0, 0, -0.5 * 9.81 * t * t])
    assert np.linalg.norm(Y - ana) <= 0.1 * np.linalg.norm(ana - X0[:3]), (Y, ana)


def test_exp07_hunt_and_butcher():
    sc = exp07.build(); rec = {}; w = sc['world']
    step(sc, exp07.script(sc, rec))
    assert rec['dead'] and len(rec['throws']) <= 8, rec.get('throws')
    assert rec['parts'] >= 2 and rec['knife_held']
    w.ledger.check_closed(); w.check_state((w.core.poses64(np.array(w.core.ids(), np.uint32)),))


def test_animals_snapshot_bit_identical():
    w, o = hare_world(); track(w, o, 300); blob = w.save(); track(w, o, 300); a = (w.state_hash(), w.animals.a[o]['mode'], w.animals.a[o]['energy'])
    w2 = World.restore(blob, 2); track(w2, o, 300); assert (w2.state_hash(), w2.animals.a[o]['mode'], w2.animals.a[o]['energy']) == a
