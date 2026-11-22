"""EXP06 농경(REQUIREMENTS 4절, G01 G02 F03 O03, 위임 결정 A68~A71). 기준은 돌리기 전에 적었다(장부 A, 재현 비트 동일):
- 심기: 스크립트 제어기(B 명령만)가 작업대의 씨앗을 쥐고 돌아서서 쪼그려(M9) 땅에 놓는다. 씨앗이 지형에 닿아 놓은 곳 5 cm 안에 있다.
- 물 주기: 물그릇(2 L)을 들어 씨앗 위에서 기울여 0.5 L 넘게 붓는다. 씨앗이 그 물을 먹는다(제 질량만큼, 개체가 떠나기 전에).
- 기르기: 개체가 떠난 뒤 빨리감기로 150일 안에 싹 트고 여문다(씨앗 수 유한, 1개 이상).
- 거두기: 개체가 돌아와 쪼그려 씨앗 하나를 쥐고 당긴다. 손에 든 것은 실제 물체(씨앗 재료, 몸체, 장부 질량 > 0)이고 꼭지에 달린 씨앗 수가 준다.
- 물 수지·질량 장부가 처음부터 끝까지 닫힌다(1e-9). 흙 물·질소, 지표수, 용기, 공기 증기 배열 = 장부.
- 저장 → 복원 → 계속이 비트 동일하다: 개체가 쪼그려 있는 상세 구간, 빨리감기 구간.
- 속도(P08 ≥ 4배)는 test_p08_speed가 본다."""
import numpy as np
from wsim.experiments import exp06
from wsim.experiments.exp01 import step
from wsim.w_world.world import World
from wsim.i_interface.puppet import Puppet, run
from wsim.m_matter import materials


def test_exp06_sow_water_grow_harvest():
    sc = exp06.build(); w = sc['world']; rec = {}
    step(sc, exp06.sow(sc, rec))
    assert rec['seed_picked'] and rec['seed_on_ground'], rec
    step(sc, exp06.water_seed(sc, rec))
    assert rec['bowl_picked'] and rec['poured'] > 0.5, rec
    sd = sc['seed']; imb = materials.get('seed')['plant']['imbibe']
    assert w.ledger[('water', sd)] >= imb * w.ledger[('object', sd)] * (1 - 1e-9)
    w.ledger.check_closed(); w.water.check(); w.air.check()
    exp06.leave_and_grow(sc, rec)
    assert w.plants.p and all(r['stage'] == 'mature' for r in w.plants.p.values()) and rec['days'] <= 150, rec
    pid = sorted(w.plants.p)[0]; n = len(w.plants.p[pid]['seeds'])
    assert 1 <= n <= materials.get('seed')['plant']['max_seeds']
    exp06.come_back(sc); step(sc, exp06.harvest(sc, rec))
    o = rec['held_obj']
    assert rec['seed_gripped'] and o is not None and w.objects[o]['material'] == 'seed' and w.objects[o]['body'] is not None, rec
    assert w.ledger[('object', o)] > 0 and rec['attached1'] < rec['attached0'], rec
    w.ledger.check_closed(); w.water.check(); w.air.check()


def test_exp06_restore_squatting_and_fast_forward():
    sc = exp06.build(sow_days=0); w = sc['world']; p = sc['puppet']; rec = {}
    step(sc, exp06.sow(sc, rec)); step(sc, p.squat(True))
    blob = w.save(); step(sc, p.wait(0.6)); a = w.state_hash()
    w2 = World.restore(blob, 4); p2 = Puppet(w2, sc['k']); p2.row = p.row.copy(); p2.posture = 1
    run(w2, [p2], p2.wait(0.6)); assert w2.state_hash() == a
    step(sc, p.squat(False)); w.remove_agent()
    for _ in range(2000):
        w.control_tick()
        if not [b for b in w.core.active_ids() if b in w.body_obj]: break
    w.fast_forward(24 * 20); blob = w.save(); w.fast_forward(72); a = (w.state_hash(), repr(w.plants.p), w.water.soil.S.tobytes())
    w3 = World.restore(blob, 4); w3.fast_forward(72); assert (w3.state_hash(), repr(w3.plants.p), w3.water.soil.S.tobytes()) == a
