"""던지기 놓기 A 명령(A166). 기준은 돌리기 전에 적었다:
- world.throw: 오른손에 쥔 0.4 kg 돌을 몸통 기준 15 m/s(앞 아래 30°)로 던지면 한 제어 틱 뒤 돌 속도가 15 m/s ±3%, 방향이 명령 방향 2° 안이고,
  손은 더 쥐지 않는다. 그 팔의 일(physio.wk1)이 ½·m·(v² − 놓기 전 손 속도²)만큼 ±1% 는다.
  (처음에 '앞 위 30°'로 적었다: 이 장면은 돌이 손바닥 아래 매달려 있어 위로 주면 놓인 돌이 손에 부딪혀 9.5 m/s로 꺾였다. 물리가 맞다.
  A 명령 시험이라 손에서 멀어지는 방향으로 바꿨고 판정은 그대로다. 손을 비키는 자세는 B가 잡는다: 아래 L2 시험)
- 상한: 2 kg 돌을 19 m/s로 명령하면 body_spec.throw_vmax(2) ±3%로 난다(문헌 상한, 0.8 kg 넘으면 0.8 kg 운동 에너지 그대로).
- L2 던지기(B 실행기, 잡음 끔): 0.4 kg 돌을 15 m/s로 던지면 놓인 돌이 15 m/s ±3%, 계획 방향 2° 안으로 난다(밀어 던지는 자세로 놓은 돌이 손에 걸리지 않는다).
- 계약: 손이 1~2 밖이거나 속도가 50 m/s 넘거나 유한하지 않은 던지기 명령은 없음(0)이 된다."""
import numpy as np
from origo.w_world.world import World
from origo.i_interface.puppet import Puppet, run
from origo.i_interface import body_spec as bs, contract
from origo.o_optics.scene import quat_mat
from origo.experiments.common import launch_dir


def held_stone(kg):
    w = World(seed=0, threads=2); k = w.add_agent(0.0, 0.0, 0.0); p = Puppet(w, k)
    hx = np.array([0.04, 0.03, 0.02]) * (kg / (2600 * 8 * 0.04 * 0.03 * 0.02)) ** (1 / 3)
    x, q, _ = p.hand_pose(1); st = w.add_object('flint', 'box', hx.tolist(), x + [0, 0, -bs.HAND['half'][2] - hx[2] - 0.001], sleep_allowed=False)
    w.core.grip(k, 1); run(w, [p], p.wait(0.8)); b = w.objects[st]['body']; assert p.held(1) == b
    return w, k, p, b


def pos(w, b): return w.core.poses64(np.array([b], np.uint32))[0, :3].copy()


def torso_R(w, k): return quat_mat(w.core.poses64(np.array([w.agents[k]['torso']], np.uint32))[0][None, 3:7])[0]


def fly(w, p, b):
    x0 = pos(w, b); w.control_tick(p.row[None]); return (pos(w, b) - x0) / 0.01 + np.array([0, 0, 9.81 * 0.005])   # 한 틱 평균 속도 → 처음 속도(중력 몫)


def test_world_throw_sets_speed_and_charges_arm():
    w, k, p, b = held_stone(0.4); m = float(w.core.mass_props(b)[0])
    d = np.array([np.cos(0.5), 0.0, -np.sin(0.5)]); P = w.core.proprio()[k]; vh = np.linalg.norm(torso_R(w, k) @ (P[38:41] + [P[0], P[1], 0]))
    wk = float(w.physio.wk1[k]); v_set = w.throw(k, 1, 15.0 * d)
    assert v_set is not None and p.held(1) is None
    assert abs(float(w.physio.wk1[k]) - wk - 0.5 * m * (15.0 ** 2 - vh ** 2)) <= 0.01 * 0.5 * m * 15.0 ** 2
    v = fly(w, p, b); want = torso_R(w, k) @ d
    assert abs(np.linalg.norm(v) / 15.0 - 1) <= 0.03, v
    assert np.degrees(np.arccos(np.clip(v @ want / np.linalg.norm(v), -1, 1))) <= 2.0, (v, want)


def test_heavy_stone_capped():
    w, k, p, b = held_stone(2.0); m = float(w.core.mass_props(b)[0])
    w.throw(k, 1, [19.0, 0.0, 0.0]); v = fly(w, p, b)
    assert abs(np.linalg.norm(v) / bs.throw_vmax(m) - 1) <= 0.03, (np.linalg.norm(v), bs.throw_vmax(m), m)


def test_l2_throw_speed_and_direction():
    from origo.b_body import l2 as L2
    w, k, p, b = held_stone(0.4); X = pos(w, b); rel = np.array([0.35, -0.25, 1.35]); tgt = rel + [10.0, 0, 0]
    d = launch_dir(rel, tgt, 15.0); off = p.in_hand(X, 1); _, q, _ = p.hand_pose(1); out = {}
    def go():                                                          # experiments.common.throw와 같은 순서, 실행 잡음만 끈다
        yield from p.goto(1, rel - d * 0.4, q=q, T=0.6, tool_point=X); yield from p.wait(0.3)
        for _ in p.l2(L2.THROW, [*p.to_body(rel), *p.dir_body(d), 15.0, 0.4, *off], 1, noise=False):
            if p.held(1) is None and 'x' not in out: out['x'] = pos(w, b)
            elif 'x' in out and 'v' not in out: out['v'] = (pos(w, b) - out['x']) / 0.01
            yield
    run(w, [p], go())
    v = out['v']
    assert abs(np.linalg.norm(v) / 15.0 - 1) <= 0.03, v
    assert np.degrees(np.arccos(np.clip(v @ d / np.linalg.norm(v), -1, 1))) <= 2.0, (v, d)


def test_bad_throw_commands_dropped():
    c = np.zeros(4, contract.CMD); c['throw'] = [[2, 1, 0, 0], [3, 1, 0, 0], [1, 60, 0, 0], [1, np.nan, 0, 0]]
    t = contract.unpack_throw(c)
    assert t[0, 0] == 2 and np.allclose(t[0, 1:], [1, 0, 0]) and not t[1:].any()
