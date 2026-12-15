"""태어나기 1단계 '보충'(A135, 사용자 결정 2026-12-09). 기준은 돌리기 전에 적었다:
- 끔(기본): 죽어도 아무도 들어오지 않는다(지금과 같다).
- 켬: 죽은 사람이 사체가 된 뒤 정한 시간(시험 1초)이 지나면 그 사람의 처음 자리(놓인 자리, 1 cm 안)에서 어른 한 명이 들어온다.
  그 사람이 앉았던 자리(C 칸)를 받고, 한 번도 쓴 적 없는 사람 번호를 받으며 부모는 없다. 사람 수는 처음 수를 넘지 않는다.
  들어온 몸의 물·위 계정은 바깥 계정에서 온다(바깥이 몸 물만큼 준다). 장부는 내내 닫혀 있다.
- 처음 자리가 막혀 있으면(사체 등 물체나 사람이 1 m 안) 그 둘레 1.5 m·3 m 고리에서 첫 빈자리로 들어오고, 들어온 몸통과 물체·사람의 거리가 1 m 넘는다.
- 저장 → 복원: 기다리는 도착이 있는 스냅숏을 복원해 같은 행동으로 돌리면 같은 틱에 들어오고 상태 해시가 같다.
- 러너: 사체가 생긴 세계를 복원해 러너를 다시 띄워도 칸 표가 세계의 사람 표에서 나온다(살아 있는 사람만 그 자리, 버스 칸 수는 처음 수).
  켬이면 새 사람이 죽은 사람의 버스 칸을 다시 쓰고, 그 칸 관측의 살아 있음이 0 → 1로 바뀐다.
- B: 죽은 칸에 남은 L2 동작은 버린다(새 사람이 물려받지 않는다).
- 감각(human-mind 후속 8·9, A158): 3명 → 2명 → 새 사람, 2명 → 1명 → 새 사람 둘 다, 죽은 직후와 새 사람이 들어온 바로 그 제어 틱 뒤 감각 묶음을 만들 수 있다
  (예전엔 직전 틱 촉각 배열이 사람 하나 적어 3명은 ValueError, 1명은 넓혀 복사돼 새 사람이 남의 촉각을 받았다). 새 사람의 촉각 힘은 0, 남은 사람 촉각은 그대로다.
  개체별 배열(촉각·물·입·몸 신호·소리·시선) 하나라도 줄 수가 사람 수와 다르면 build_senses는 ValueError를 낸다(조용히 넓히거나 0으로 두지 않는다).
- Env: Env(n_agents=2, birth=1).people()는 두 사람(번호 0·1, 칸 0·1, 들어온 틱 0, 죽음 없음, 부모 없음)이고, 저장 → 복원 뒤에도 같다. 설정에 birth가 들어간다.
- 겉모습(4-나): 사람마다 옷·머리카락·피부 색 묶음이 다르고(처음 12명은 윗옷·아랫옷 짝이 모두 다르다), 충돌 형상 시험(test_o02)은 그대로다.
  개체 0의 눈(기본 사양 128², 1.2 rad)에서 5 m 앞에 0.8 m 간격으로 선 8명(사람 1~8)의 윗옷(땅 위 1.2 m)·아랫옷(0.6 m) 3×3 화소 평균 색을 재면,
  어느 두 사람이든 윗옷이나 아랫옷 가운데 하나의 RGB 거리가 15 이상이다(눈 잡음 ±3의 5배)."""
import threading, time
import pytest
import numpy as np
from origo.w_world.world import World
from origo.i_interface import contract
from origo.b_body import physiology as P

STILL = lambda n: np.tile(contract.zero_row(), (n, 1))


def world(n=2, birth=1, delay=1.0):
    w = World(seed=0, threads=2, birth=birth); w.birth_delay_s = delay
    for i in range(n): w.add_agent(3.0 * i, 0.0, 0.0)
    return w


def ticks(w, n):
    for _ in range(n): w.control_tick(STILL(len(w.agents)))


def torso_xy(w, k): return w.core.poses64(np.array([w.agents[k]['torso']], np.uint32))[0][:2]


def kill(w, k): w.physio.T[k] = P.COLD_DEAD - 1.0


def test_birth_off_nobody_comes():
    w = world(birth=0); ticks(w, 20); kill(w, 0); ticks(w, 800)
    assert len(w.agents) == 1 and not w.arrivals


def test_replacement_arrives_at_home_in_dead_seat():
    w = world(); ticks(w, 20)
    ext0 = w.ledger[('external', 'world')]
    # 0번을 처음 자리에서 2.5 m 옮긴 뒤 죽인다(사체가 처음 자리를 막지 않게)
    for _ in range(250): C = STILL(2); C[0, 1] = 1.0; w.control_tick(C)
    kill(w, 0); ticks(w, 300)
    assert len(w.agents) == 1 and len(w.arrivals) == 1
    p_dead = 0; assert w.people[p_dead]['died'] is not None
    ticks(w, 200)
    assert len(w.agents) == 2, len(w.agents)
    p_new = w.person_of[-1]
    assert p_new == 2 and w.people[p_new]['seat'] == w.people[p_dead]['seat'] and w.people[p_new]['parents'] == ()
    assert np.linalg.norm(torso_xy(w, 1) - np.array(w.people[p_dead]['home'][:2])) < 0.01, torso_xy(w, 1)
    # 바깥 계정: 사체의 마른 몫만큼 나가고(기존 규칙), 새 몸 물만큼 더 나갔다
    assert w.ledger[P.water_acc(1)] > 0 and w.ledger[('external', 'world')] < ext0 - P.WATER0 * 0.999
    w.ledger.check_closed()
    ticks(w, 300); assert len(w.agents) == 2                           # 처음 수를 넘지 않는다


def test_blocked_home_uses_free_ring_spot():
    w = world(); ticks(w, 20); home = np.array(w.people[0]['home'][:2])
    kill(w, 0); ticks(w, 300)                                        # 사체가 처음 자리에 눕는다
    o = w.corpses[-1][2]; ticks(w, 200)
    assert len(w.agents) == 2
    X = torso_xy(w, 1); d_home = np.linalg.norm(X - home)
    assert 1.4 < d_home < 3.1, d_home
    assert np.linalg.norm(X - w.centroids([o])[0][:2]) > 1.0 and np.linalg.norm(X - torso_xy(w, 0)) > 1.0


def test_pending_arrival_survives_save_restore():
    w = world(); ticks(w, 20); kill(w, 0); ticks(w, 300)
    assert w.arrivals
    blob = w.save(); ticks(w, 300); h = w.state_hash(); n = len(w.agents)
    w2 = World.restore(blob, 2); ticks(w2, 300)
    assert len(w2.agents) == n == 2 and w2.state_hash() == h and w2.people == w.people


def test_runner_seats_come_from_world_roster():
    from origo.b_body import contract_c as CC
    from origo.b_body.ring import CRing, OBS_SEQ, ACT_SEQ, STOP
    from origo.o_optics.bus import RING
    from origo.w_world.runner import Runner
    w = world(); ticks(w, 20); kill(w, 0); ticks(w, 300); assert len(w.agents) == 1
    w = World.restore(w.save(), 2)
    ring = CRing(2); stop = threading.Event(); seen = []

    def c_loop():
        s = 0
        while not stop.is_set():
            if ring.ctr[OBS_SEQ] >= s:
                o = ring.obs[s % RING].copy(); seen.append(o['body'][:, 7].copy())
                a = CC.still(2); a['l2'][0] = 1 if s < 3 else 0; ring.act[s % RING] = a; ring.ctr[ACT_SEQ] = s; s += 1   # 죽은 칸에 L2 시작을 보낸다(버려져야 한다)
            else: time.sleep(1e-4)
    th = threading.Thread(target=c_loop, daemon=True); th.start()
    r = Runner(w, render=False, sound=False, fake={}, b_body=dict(seed=0, cring_args=ring.args()), agent_slots=2)
    try:
        assert len(r.S) == 2 and r.slots == [1], r.slots
        for _ in range(250): r.control_tick()
        assert len(r.w.agents) == 2 and sorted(r.slots) == [0, 1] and r.slots[1] == 0, r.slots
        for _ in range(30): r.control_tick()
        alive0 = np.array([v[0] for v in seen]); i = int(np.argmax(alive0 > 0.5))
        assert alive0[0] == 0 and i > 0 and (alive0[i:] == 1).all()
    finally:
        stop.set(); ring.ctr[STOP] = 1; r.close(); th.join(5); ring.close()


def test_bbody_drops_l2_of_dead_seat():
    from origo.b_body import contract_c as CC
    from origo.b_body.bbody import BBody
    w = world(n=1, birth=0); ticks(w, 5)
    S = contract.build_senses(w, w.clock.tick, -1); b = BBody(1)
    a = CC.still(1); a['l2'] = 1; a['l2_args'][0, :3] = [0.3, 0.0, 0.0]; a['l2_args'][0, 3] = 1.0
    b.act(a, S); assert b.l2.run[0] is not None
    S['body'][:, 7] = 0.0; b.act(CC.still(1), S); assert b.l2.run[0] is None


def test_people_have_distinct_looks():
    from origo.o_optics import skin
    pairs = {(skin.LOOKS[i]['top'], skin.LOOKS[i]['bottom']) for i in range(12)}
    assert len(pairs) == 12
    w = world(n=1, birth=0); t = w.core.triangles(w.agents[0]['torso'])
    a, b = skin.parts('torso/0', t), skin.parts('torso/1', t)
    assert not np.array_equal(a['body']['color'], b['body']['color'])
    assert np.array_equal(skin.parts('torso', t)['body']['color'], a['body']['color'])   # 번호 없으면 0번 묶음


def test_env_people_and_birth_config():
    from origo.b_body import contract_c as CC
    from origo.b_body.env import Env
    env = Env(seed=0, n_agents=2, render=False, sound=False, threads=2, birth=1)
    try:
        env.reset()
        for _ in range(5): env.step(CC.still(2))
        P = env.people()
        assert P == [dict(person=i, seat=i, born=0, died=None, parents=()) for i in range(2)], P
        assert env.cfg['birth'] == 1
        blob = env.save(); env.step(CC.still(2)); env.restore(blob); assert env.people() == P
    finally:
        env.close()


def test_eight_people_distinguishable_in_eye_at_5m():
    import itertools
    from origo.w_world.runner import Runner
    from origo.i_interface import body_spec as bs
    D, n, gap = 5.0, 8, 0.8
    w = World(seed=0, threads=2); w.add_agent(0, 0, 0); ys = [(j - (n - 1) / 2) * gap for j in range(n)]
    for y in ys: w.add_agent(D, y, np.pi)
    for _ in range(80): w.control_tick()
    r = Runner(w, render=True, sound=False, b_procs=False, fake=None)
    try:
        for _ in range(8): r.control_tick()
        r.run(0.0); img = r.bus.latest(0).astype(float)
    finally:
        r.close()
    res = img.shape[0]; c = (res - 1) / 2; f = (res / 2) / np.tan(bs.CAMERA['fov'] / 2)
    def color(y, h):
        u, v = int(round(c - f * y / D)), int(round(c + f * (bs.EYE_Z - h) / D))
        return img[v - 1:v + 2, u - 1:u + 2].reshape(-1, 3).mean(0)
    look = [(color(y, 1.2), color(y, 0.6)) for y in ys]
    worst = min(max(np.linalg.norm(a[0] - b[0]), np.linalg.norm(a[1] - b[1])) for a, b in itertools.combinations(look, 2))
    assert worst >= 15, worst


@pytest.mark.parametrize('n', [3, 2])
def test_senses_right_after_arrival(n):
    w = world(n=n); ticks(w, 20)
    for _ in range(250): C = STILL(n); C[0, 1] = 1.0; w.control_tick(C)
    kill(w, 0); ticks(w, 300); assert len(w.agents) == n - 1
    assert len(contract.build_senses(w, w.clock.tick, -1)) == n - 1
    while len(w.agents) == n - 1: ticks(w, 1)
    t_old = w.last_touch[:n - 1].copy()
    S = contract.build_senses(w, w.clock.tick, -1)
    assert len(S) == n and np.all(S['touch'][n - 1, :, 0] == 0) and np.allclose(S['touch'][:n - 1, :, 0] * contract.AREAS, t_old[:, :, 0])
    assert len(w.last_touch) == len(w.bodywater.mouth_obj) == len(w.acoustics.out if w.acoustics.out is not None else w.agents) == n   # 1명 → 2명은 예전엔 넓혀 복사돼 오류 없이 지나갔다: 줄 수로 본다


def test_senses_refuse_rows_out_of_step():
    w = world(n=2); ticks(w, 5)
    w.last_touch = w.last_touch[:1]
    with pytest.raises(ValueError, match='touch'): contract.build_senses(w, w.clock.tick, -1)
