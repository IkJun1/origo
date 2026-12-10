"""B 생리 1b: 눕기(BD7)·잠(BP4)·사체(BP6). 기준은 돌리기 전에 적었다:
- 눕기: 자세 2 명령에서 1.5초 안에 몸통 캡슐이 누운 꼴이고 몸통 원점이 땅 위 0.20 m(±1 cm), 감각 자세 2. 누운 채 1 m/s 걷기 명령을 2초 줘도 5 cm 안.
  자세 0으로 돌리면 2초 안에 서고(원점이 땅 위 0.90 m ±1 cm) 다시 걷는다.
- 잠: 28 °C에서 졸림 0.5로 누우면 600~610초에 잠들고, 자는 동안 졸림이 S0·exp(−t / 4.2 h)(±1%)로 줄고, 졸림 0.09 밑에서 깬다(잠든 뒤 7.2 ± 0.1시간).
  자는 동안 깨어 있음 신호 0이고 몸이 축 늘어진다. 1 Pa 넘는 소리가 귀에 오면 깬다. 졸림 0.1(0.15 밑)이면 누워도 잠들지 않는다.
- 쓰러짐: 의식을 잃으면 서기 명령에도 2초 안에 눕는다.
- 사체: 두 개체 중 앞(0번)이 죽으면 2초 안에 살 물체 60 kg(±1e-9) 하나가 몸통 자리(30 cm 안)에 생기고 개체가 하나 준다. 남은 개체(이제 0번)의 몸 물 계정 잔액이
  죽기 전 1번 계정과 같다. 장부 닫힘, 저장 → 복원 → 계속이 비트 동일하다."""
import numpy as np
from origo.w_world.world import World
from origo.i_interface import contract
from origo.i_interface import body_spec as bs
from origo.b_body import physiology as P


def world(n=1):
    w = World(seed=0, threads=2)
    for i in range(n): w.add_agent(3.0 * i, 0.0, 0.0)
    return w, w.physio


def ticks(w, C, n):
    for _ in range(n): w.control_tick(C[:len(w.agents)])


def torso(w, k=0): return w.core.poses64(np.array([w.agents[k]['torso']], np.uint32))[0]


def height(w, k=0):
    X = torso(w, k); return X[2] - w.ground(X[0], X[1])


def walk_cmd(n, v=1.0):
    C = np.tile(contract.zero_row(), (n, 1)); C[:, 0] = v; return C


def test_lie_down_cannot_walk_and_stand_up_again():
    w, p = world(); C = walk_cmd(1, 0.0)
    w.posture[0] = 2; ticks(w, C, 150)
    assert w.lying(0) and abs(height(w) - 0.20) <= 0.01, (w.torso_shape[0], height(w))
    assert contract.build_senses(w, w.clock.tick, -1)['posture'][0] == 2
    C = walk_cmd(1); x0 = torso(w)[:2]; ticks(w, C, 200)
    assert np.linalg.norm(torso(w)[:2] - x0) < 0.05
    w.posture[0] = 0; ticks(w, walk_cmd(1, 0.0), 200)
    assert not w.lying(0) and abs(height(w) - bs.TORSO['z']) <= 0.01, height(w)
    x0 = torso(w)[:2]; ticks(w, C, 200); assert np.linalg.norm(torso(w)[:2] - x0) > 1.5


def sleep_run(w, p, hours, dt=10.0, on=None):
    t = 0.0; log = []
    while t < hours * 3600:
        w.air.T[:] = P.K0 + 28.0
        if on: on(t)
        p.step(dt); t += dt; log.append((t, bool(p.asleep[0]), float(p.S[0])))
    return log


def test_sleep_onset_decay_and_waking():
    w, p = world(); w.posture[0] = 2; ticks(w, walk_cmd(1, 0.0), 150); assert w.lying(0)
    p.S[0] = 0.5; log = sleep_run(w, p, 9.0)
    t_on = next(t for t, a, _ in log if a); S_on = next(S for t, a, S in log if a)
    assert 600 <= t_on <= 610, t_on
    t_off = next(t for t, a, _ in log if t > t_on and not a)
    mid = [(t, S) for t, a, S in log if t_on + 3600 <= t <= t_on + 3610]
    t1, S1 = mid[0]; assert abs(S1 / (S_on * np.exp(-(t1 - t_on) / P.TAU_SLEEP)) - 1) <= 0.01, (S1, S_on)
    assert abs((t_off - t_on) / 3600 - 7.2) <= 0.1, (t_off - t_on) / 3600
    # 자는 동안 신호·축 늘어짐, 큰 소리에 깸
    p.S[0] = 0.5; p.lie_t[0] = P.LATENCY; p.step(10.0); assert p.asleep[0] and p.sig[0, 6] == 0
    w.acoustics.out = np.full((1, 2, 160), 2.0, np.float32); p.step(1.0); assert not p.asleep[0]
    w.acoustics.out = None
    # 덜 졸리면 잠들지 않는다
    p.S[0] = 0.1; log = sleep_run(w, p, 0.5); assert not any(a for _, a, _ in log)


def test_unconscious_body_falls_down():
    w, p = world(); C = walk_cmd(1, 0.0)
    p.T[0] = P.COLD_OUT - 0.5; ticks(w, C, 100); assert p.out[0]
    ticks(w, C, 200); assert w.lying(0) and abs(height(w) - 0.20) <= 0.01, height(w)


def test_death_turns_body_into_corpse_and_shifts_agents():
    w, p = world(2); C = walk_cmd(2, 0.0); ticks(w, C, 50)
    m1 = w.ledger[P.water_acc(1)]; X0 = torso(w, 0)[:3]; n_obj = len(w.objects)
    p.T[0] = P.COLD_DEAD - 1.0; ticks(w, C, 100); assert p.dead[0]
    ticks(w, C, 200)
    assert len(w.agents) == 1 and len(w.objects) == n_obj + 1, (len(w.agents), len(w.objects))
    o = w.corpses[-1][2]
    assert w.objects[o]['material'] == 'flesh' and abs(w.ledger[('object', o)] - P.MASS) < 1e-9
    assert np.linalg.norm(w.centroids([o])[0][:2] - X0[:2]) < 0.3
    assert abs(w.ledger[P.water_acc(0)] - m1) < 1e-3 and P.water_acc(1) not in w.ledger.index   # 남은 개체의 계정이 0번으로 당겨졌다(그동안 숨·피부로 조금 줄었다)
    assert not p.dead.any() and len(p.T) == 1
    w.ledger.check_closed()
    blob = w.save(); ticks(w, C, 200); h = w.state_hash()
    w2 = World.restore(blob, 2); ticks(w2, C, 200); assert w2.state_hash() == h
