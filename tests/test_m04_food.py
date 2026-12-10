"""M04 음식(익음·부패)·C04 익은 음식·G04 사체 부패(A85). 기준은 돌리기 전에 적었다(장부 A, 재현 비트 동일):
- 익음: 날고기 덩이(5 cm)를 작은 화덕 받침돌 위에서 구우면 익음 정도 ≥ 0.9, 재료가 익은 고기로 바뀌고 색이 바뀐다. 불 없이 두면 익지 않는다.
  익는 동안 내보낸 익는 냄새 = F_COOK × 질량 × 익음 정도 ± 1%(A117, 익지 않는 고기는 내지 않는다. 질량은 익은 고기로 바뀔 때 물이 빠진 만큼 준다, A138).
- 부패(빨리감기, 기온 20 °C 고정 기후): 2일 뒤 썩음 정도가 1 − e⁻¹(0.632) ±10%, 질량이 처음의 60% × 썩음 정도만큼 줄어든다(1e-9).
  4 °C 기후에서는 2일 뒤 썩음 정도가 20 °C의 1/3 이하다. 익은 고기는 같은 20 °C에서 날것보다 덜 썩는다.
- 사체: 죽은 산토끼는 잠들고(빨리감기 가능) 10일 뒤 썩음 정도 ≥ 0.9, 산 산토끼(상세에서 같은 한 시간 과정을 거친다)는 썩지 않는다.
- 장부가 닫히고, 부패 중 저장 → 복원 → 빨리감기가 비트 동일하다."""
import numpy as np
from origo.w_world.world import World
from origo.experiments import exp05
from origo.c_chem import odor

FLAT20 = dict(t_mean=20.0, t_amp=0.0, t_day=0.0, t_noise=0.0, rain_scale=0.0)


def settle(w):
    for _ in range(3000):
        w.control_tick()
        if not [b for b in w.core.active_ids() if b in w.body_obj]: return


def meat(w, pos, material='flesh'):
    return w.add_object(material, 'box', [0.025, 0.025, 0.025], pos)


def test_cooking_on_a_hearth():
    w = World(seed=0, threads=2, air=dict(half=16.0, height=8.0))
    w.add_object('granite', 'box', [0.3, 0.3, 0.02], [0, 0, 0.02], static=True)
    fuel, top = exp05.hearth(w, np.zeros(2), th=0.03, side=True, z0=0.04)
    m = meat(w, [0, 0, top + 0.026]); cold = meat(w, [1.0, 1.0, 0.026]); m0 = w.ledger[('object', m)]
    for _ in range(50): w.control_tick()
    assert exp05.ignite(w, fuel[:2]) is not None
    for _ in range(600 * 100):
        w.control_tick()
        if w.food.st.get(m, {}).get('c', 0) >= 0.95: break
    assert w.food.st[m]['c'] >= 0.9 and w.objects[m]['material'] == 'cooked_flesh', w.food.st.get(m)
    assert w.fire.colors[m] != tuple(np.round(np.array([0.52, 0.42, 0.32]), 3))
    assert w.food.st.get(cold, dict(c=0))['c'] == 0 and w.objects[cold]['material'] == 'flesh'
    keep = (1 - 0.74) / (1 - 0.65); c = w.food.st[m]['c']                    # 익은 고기로 바뀔 때(c = 0.5) 물이 빠져 질량이 keep배(A138)
    want = odor.F_COOK * m0 * (0.5 + keep * (c - 0.5)); assert abs(w.odor.emitted['cooked'] / want - 1) < 0.01, (w.odor.emitted['cooked'], want)
    w.ledger.check_closed()


def rot_after(climate, days=2, material='flesh'):
    w = World(seed=0, threads=2, climate=climate); o = meat(w, [2.0, 2.0, 0.026], material); settle(w)
    m0 = w.ledger[('object', o)]; w.fast_forward(24 * days)
    return w, o, m0


def test_rot_rate_temperature_and_mass():
    w, o, m0 = rot_after(FLAT20); r = w.food.st[o]['r']
    assert abs(r / (1 - np.exp(-1)) - 1) <= 0.10, r
    assert abs((m0 - w.ledger[('object', o)]) - 0.6 * m0 * r) <= 1e-9 * m0
    w4, o4, _ = rot_after(dict(FLAT20, t_mean=4.0)); assert w4.food.st[o4]['r'] <= r / 3, (w4.food.st[o4]['r'], r)
    wc, oc, _ = rot_after(FLAT20, material='cooked_flesh'); assert wc.food.st[oc]['r'] < r
    for x in (w, w4, wc): x.ledger.check_closed()


def test_carcass_decays_live_animal_does_not_and_restore():
    w = World(seed=0, threads=2, climate=FLAT20)
    dead = w.animals.add('hare', [3.0, 0.0, 0.0]); live = w.animals.add('hare', [-3.0, 0.0, 0.0])
    w.animals._die(dead, 'test')                                                  # 죽이는 물리는 EXP07이 본다(여기는 부패)
    for _ in range(200): w.control_tick()
    w.food.hourly(w.hour_wx(1_800_000)); assert live not in w.food.st             # 산 동물은 썩지 않는다
    w.animals.a.pop(live); w.remove_object(live, w.ash_account())                # 산 동물은 빨리감기 전에 내보낸다(잠들지 않는다)
    settle(w); assert not w.core.is_active(w.objects[dead]['body'])
    w.fast_forward(24 * 5); blob = w.save(); w.fast_forward(24 * 5); a = (w.state_hash(), repr(w.food.st))
    r = World.restore(blob, 2); r.fast_forward(24 * 5); assert (r.state_hash(), repr(r.food.st)) == a
    assert w.food.st[dead]['r'] >= 0.9
    w.ledger.check_closed()
