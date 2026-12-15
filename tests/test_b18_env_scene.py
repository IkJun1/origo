"""Env 장면·시작 몸 상태(A146, C 사용자 요청). 기준은 돌리기 전에 적었다:
- 잘못된 설정(모르는 종류·키, 글리코겐 가득보다 낮은 배고픔 0.32 밑, 목마름 0~1 밖, 없는 사람 번호)은 Env()에서 프로세스를 띄우기 전에 ValueError.
- build_world(사람 2명): 고기 3개가 사람 0 처음 자리에서 수평 0.8~1.2 m, 물그릇 하나가 사람 0 왼쪽(+y) 1.5 m(± 0.01)에 물 1 kg,
  웅덩이(반지름 1 m)가 사람 1 앞 3 m에. 같은 시드면 고기 자리가 같고 다른 시드면 다르다. 장부가 닫힌다.
- 웅덩이 물은 5초 뒤에도 90 % 넘게 웅덩이 둘레 1.3 m 안에 있다(흘러 사라지지 않는다).
- 시작 몸: 사람 0 배고픔 0.8, 목마름 0.5, 체온 310 K, 졸림 0.6(± 1e-6). 사람 1은 기본(0.32, 0, 310.15, 0).
- 웅덩이(물 격자 1 m 칸을 따른다: 앞 2 m, 반지름 1 → x 1~3 m)로 0.5 m/s로 1.2초 걸어간 뒤 쪼그려 먹기 명령이면 2초에 20 g(± 2 g)을 마신다(물가 마시기 시험 test_f04와 같은 양).
- hare_tame(A164, human-mind 후속 13): build_world가 EXP07 토끼(SPECIES['hare'], 0.8 m 안에서만 달아남)를 놓고, hare는 야생 토끼(hare_wild)다.
- Env(scene, body, 렌더 끔): reset 관측의 배고픔이 0.9(± 1e-3). 20스텝 뒤 저장 → 5스텝 → 복원 → 같은 5스텝 관측이 비트 같다(시각 제외)."""
import numpy as np
import pytest
from origo.b_body.env import Env, build_world
from origo.b_body import contract_c as CC
from origo.i_interface import contract


def cfg(seed=0, scene=(), body=None, n=2):
    return dict(seed=seed, n_agents=n, spec='basic', render=False, sound=False, nature=False, physio_rate=2.0, threads=2, birth=0, predators=0,
                head_turn=False, scene=list(scene), body=body)


SCENE = [dict(kind='meat', n=3, r=(0.8, 1.2)), dict(kind='bowl', r=1.5, ang=np.pi / 2), dict(kind='pond', around=1, r=3.0, ang=0.0, size=1.0)]
BODY = [dict(hunger=0.8, thirst=0.5, temp=310.0, sleepy=0.6), {}]


@pytest.mark.parametrize('scene, body', [([dict(kind='cake')], None), ([dict(kind='meat', where=1)], None), ([dict(kind='meat', around=5)], None),
                                         ([], dict(hunger=0.1)), ([], dict(thirst=1.5)), ([], dict(mood=1.0)), ([], [{}, {}, {}])])
def test_bad_settings_rejected(scene, body):
    with pytest.raises(ValueError): Env(n_agents=2, scene=scene, body=body)


def meat(w): return [o for o, v in w.objects.items() if v['material'] == 'flesh' and v['body'] is not None]


def pond_kg(w, c, r):
    s = w.water.surf; xc = s.o[0] + (np.arange(s.h.shape[1]) + 0.5) * s.cell; yc = s.o[1] + (np.arange(s.h.shape[0]) + 0.5) * s.cell
    X, Y = np.meshgrid(xc, yc); return float(s.h[np.hypot(X - c[0], Y - c[1]) < r].sum()) * 1000.0 * s.cell ** 2


def test_scene_and_body():
    w = build_world(cfg(scene=SCENE, body=BODY))
    M = meat(w); d = [np.hypot(*w.body_frame(o)[1][:2]) for o in M]
    assert len(M) == 3 and all(0.8 <= x <= 1.2 for x in d), d
    con = w.water.containers; (b,) = list(con.c)
    assert np.allclose(w.body_frame(b)[1][:2], [0.0, 1.5], atol=0.01) and abs(w.ledger[con.account(b)] - 1.0) < 1e-9
    kg0 = pond_kg(w, (6.0, 0.0), 1.3); assert kg0 > 100, kg0
    s = w.physio.signals()
    assert np.allclose(s[0, :4], [0.8, 0.5, 310.0, 0.6], atol=1e-6) and np.allclose(s[1, :4], [0.32, 0.0, 310.15, 0.0], atol=1e-6), s[:, :4]
    w.ledger.check_closed()
    r = np.stack([contract.zero_row()] * 2)
    for _ in range(500): w.control_tick(r)
    assert pond_kg(w, (6.0, 0.0), 1.3) > 0.9 * kg0
    w.ledger.check_closed()
    same = [w2.body_frame(o)[1] for w2 in [build_world(cfg(scene=SCENE[:1]))] for o in meat(w2)]
    again = [w2.body_frame(o)[1] for w2 in [build_world(cfg(scene=SCENE[:1]))] for o in meat(w2)]
    other = [w2.body_frame(o)[1] for w2 in [build_world(cfg(seed=1, scene=SCENE[:1]))] for o in meat(w2)]
    assert np.array_equal(same, again) and not np.allclose(same, other)


def test_drink_from_pond():
    w = build_world(cfg(scene=[dict(kind='pond', r=2.0, ang=0.0, size=1.0)], n=1)); k = 0
    acc = w.bodywater.account(k); r = np.stack([contract.zero_row()]); r[0, 0] = 0.5
    for _ in range(120): w.control_tick(r)
    r[0, 0] = 0.0; w.posture[:] = 1
    for _ in range(120): w.control_tick(r)
    w.bodywater.eat = np.array([True]); m0 = w.ledger[acc] if acc in w.ledger.index else 0.0
    for _ in range(200): w.control_tick(r)
    assert abs(w.ledger[acc] - m0 - 0.02) < 0.002, w.ledger[acc] - m0


def test_env_start_state_save_restore():
    env = Env(seed=0, n_agents=1, render=False, sound=False, threads=2, scene=[dict(kind='meat', n=2)], body=dict(hunger=0.9))
    try:
        o = env.reset(); assert abs(o['body'][0, 0] - 0.9) < 1e-3, o['body'][0, :4]
        for _ in range(20): env.step(CC.still(1))
        blob = env.save(); ref = [env.step(CC.still(1)) for _ in range(5)]
        env.restore(blob)
        for t in range(5):
            o = env.step(CC.still(1)); assert all(np.array_equal(o[f], ref[t][f]) for f in CC.OBS.names if f != 'vision'), t
    finally:
        env.close()


def test_tame_and_wild_hare():
    w = build_world(cfg(scene=[dict(kind='hare_tame', r=2.0, ang=0.0), dict(kind='hare', r=8.0, ang=np.pi)], n=1))
    sp = sorted(v['sp'] for v in w.animals.a.values())
    assert sp == ['hare', 'hare_wild'], sp
