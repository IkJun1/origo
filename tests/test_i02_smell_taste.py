"""냄새·맛(I02 확장 화학 감각, A117). 기준은 돌리기 전에 적었다(장부 A):
- 썩는 고기(썩음 정도 0.5로 놓음, 20 °C)가 공기로 내보내는 썩은 냄새 = F_DECAY × loss × 처음 질량 × k20 × (1 − r) × r × 시간 ± 5%.
  바람(1 m/s, +x) 아래 4 m 개체의 코에는 그 냄새가 오고, 바람 위 8 m 개체가 맡는 값의 20배를 넘는다. 갓 잡은 고기(r = 0)는 썩은 냄새를 내지 않는다.
  익는·풀 냄새 칸은 0이다.
- 몸 냄새: 산 개체와 산 동물이 몸 질량 × F_BODY로 내고(± 1%), 죽은 동물은 몸 냄새를 내지 않는다(썩기 시작하면 썩은 냄새).
- 풀 냄새: 산 식물 줄기가 줄기 질량 × F_GREEN으로 낸다(± 1%).
- 익는 냄새(익음 시험 `test_m04_food`), 맛(먹기 시험 `test_m04_eating`)은 그 파일에 있다.
- 모든 경우 장부가 닫힌다."""
import numpy as np
from origo.w_world.world import World
from origo.i_interface import contract
from origo.c_chem import odor
from origo.b_body import physiology
from origo.m_matter import materials
from test_g02_plants import sow, settle, A

FLAT20 = dict(t_mean=20.0, t_amp=0.0, t_day=0.0, t_noise=0.0, rain_scale=0.0)
SM = {s: i for i, s in enumerate(odor.SMELLS)}


def run(w, s, every=None):
    for i in range(int(round(s / 0.01))):
        w.control_tick()
        if every and i % 50 == 0: every()


def test_decay_odor_drifts_downwind():
    w = World(seed=0, threads=2, climate=FLAT20, air=dict(half=16.0, height=8.0, wind=(1.0, 0.0, 0.0)))
    w.add_agent(4.0, 0.0, np.pi); w.add_agent(-8.0, 0.0, 0.0)
    o = w.add_object('flesh', 'box', [0.08, 0.08, 0.08], [0.0, 0.0, 0.081]); w.add_object('flesh', 'box', [0.08, 0.08, 0.08], [0.0, 6.0, 0.081])
    run(w, 1.0)
    m0 = w.ledger[('object', o)]; w.food.st[o] = dict(c=0.0, r=0.5, m0=m0); e0 = w.odor.emitted['decay']
    S = []
    run(w, 60.0, every=lambda: S.append(contract.build_senses(w, w.clock.tick, -1)['smell'].copy()))
    rt = materials.get('flesh')['rot']; want = odor.F_DECAY * rt['loss'] * m0 * rt['k20'] * 0.25 * 60.0
    got = w.odor.emitted['decay'] - e0
    assert abs(got / want - 1) < 0.05, (got, want)
    S = np.array(S[len(S) // 2:]); down, up = S[:, 0, SM['decay']].mean(), S[:, 1, SM['decay']].mean()
    assert down > 0 and down > 20 * up, (down, up)
    assert (S[..., SM['cooked']] == 0).all() and (S[..., SM['green']] == 0).all()
    w.ledger.check_closed()


def test_body_odor_live_only():
    w = World(seed=0, threads=2, climate=FLAT20, air=dict(half=16.0, height=8.0))
    w.add_agent(0.0, 0.0, 0.0); live = w.animals.add('hare', [3.0, 0.0, 0.0]); dead = w.animals.add('hare', [-3.0, 0.0, 0.0])
    w.animals._die(dead, 'test')
    run(w, 1.0); e0 = w.odor.emitted['body']; m = w.ledger[('object', live)]
    run(w, 10.0)
    want = odor.F_BODY * (physiology.MASS + m) * 10.0; got = w.odor.emitted['body'] - e0
    assert abs(got / want - 1) < 0.01, (got, want)
    w.ledger.check_closed()


def test_live_plant_green_odor():
    w = World(seed=1, threads=2); w.fast_forward(24 * 50); sow(w, A); settle(w); w.fast_forward(24 * 30)
    stems = [r['stem'] for r in w.plants.p.values() if r['stem'] is not None]; assert stems
    run(w, 1.0); e0 = w.odor.emitted['green']; m = sum(w.ledger[('object', s)] for s in stems)
    run(w, 10.0)
    want = odor.F_GREEN * m * 10.0; got = w.odor.emitted['green'] - e0
    assert abs(got / want - 1) < 0.01, (got, want)
    w.ledger.check_closed()
