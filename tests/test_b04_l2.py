"""L2 실행기(B_REQUIREMENTS BM2·BM4). 장면 준비와 겨냥 점은 시험(C 대용)이 정답에서 몸통 기준 좌표로 정하고, 동작은 B 실행기만 한다
(실행기는 자기 손 위치·자세만 읽는다). 실행 잡음은 BM4 시험 말고는 끈다. 기준은 돌리기 전에 적었다:
- BM4: 같은 휘두르기 명령을 1,000번 계획하면 겨냥 점 흩어짐(축마다 표준편차)이 5 mm + 이동 거리의 2% ±20%, 속도 흩어짐이 5% ±20%
  (이동 거리 = 지금 도구 점에서 겨냥 점까지, 10 cm 넘게 움직인다. 짧은 움직임의 일정 몫 줄이기는 BM3 때 더했다).
- 휘두르기(EXP01 치기): 몸돌 윗면 +x 모서리 안쪽 12 mm를 아래로 5 m/s로 치면 첫 망치–몸돌 충돌 속도 5 m/s ±20%, 맞은 점이 겨냥 점 2 cm 안.
  10번 안에 조각(새 부싯돌 물체)이 생긴다(번마다 시험이 겨냥 점을 다시 잡는다).
- 누르며 움직이기 · 누르기(EXP05): 공이 끝을 그릇 바닥에 대고 105 N으로 누르기를 12번까지(번마다 바닥을 다시 잡는다) 하면 속이 3.5 cm 넘게 파이고 공이를 놓치지 않는다.
- 누르며 움직이기 · 비비기(EXP03): 숙인 막대 끝을 불판 가운데에 대고 30 N으로 x 방향 ±4 cm, 주기 0.8 s로 비비면 60초 안에 막대 끝에 불이 붙는다.
  (처음에는 60 N으로 적었다: EXP03 스크립트의 목표 깊이 2 cm × 손 강성을 힘으로 잘못 셌다. 그 스크립트가 실제로 낸 법선 힘은 평균 29 N이었고,
  60 N이면 막대 끝 지렛대(약 0.2 m)로 쥐기 토크 상한 15 N·m를 넘어 막대를 놓친다. C 대용이 주는 힘만 고쳤고 판정은 그대로다.)
- 감기(EXP11): 끈을 쥐어 이음매 위에 얹은 뒤 감기를 명령하면 묶음이 생긴다(감은 수 3).
- 던지기(EXP07): 돌을 쥐어 어깨 앞 놓는 점에서 6 m/s로 토끼 쪽에 던지면 돌이 놓이고, 떨어진 자리가 겨냥 점 0.4 m 안이다.
- 던지기 놓기(A165): 물체 점이 놓는 점 앞 0.2 m에 있으면 놓지 않고, 지난 틱만큼 더 가면 지날 자리면 그 틱에 한 번 놓는다.
  손이 놓는 점에 못 미쳐도 등속 구간 끝에는 놓는다. 일정 가속 구간에는 앞먹임 힘 1.5 kg × 가속도를 던지는 방향으로 준다."""
import numpy as np
from origo.b_body import l2 as L2, contract_c as CC
from origo.b_body.bbody import BBody, act_from_rows
from origo.i_interface import contract
from origo.o_optics.scene import quat_mat
from origo.experiments.exp01 import step
from origo.experiments.common import lowest_point, launch_dir


def frame(w, k=0):
    X = w.core.poses64(np.array([w.agents[k]['torso']], np.uint32))[0]; return X[:3], quat_mat(X[None, 3:7])[0]


def body(w, p_world, k=0):
    c, R = frame(w, k); return R.T @ (np.asarray(p_world, float) - c)


def body_dir(w, d, k=0): return frame(w, k)[1].T @ np.asarray(d, float)


def in_hand(w, p_world, h=1, k=0):
    X = w.core.poses64(np.array([w.agents[k]['hand'][h]], np.uint32))[0]; return quat_mat(X[None, 3:7])[0].T @ (np.asarray(p_world, float) - X[:3])


def b_do(sc, b, kind, args, h=1, max_s=90.0, on_tick=None):
    """C 대용: 지금 꼭두각시 명령(다른 손 그대로) + L2 명령 하나를 B에 주고, 실행기가 끝날 때까지 지연 없이 돌린다. on_tick이 참이면 멈춘다."""
    w, p = sc['world'], sc['puppet']
    for i in range(int(max_s / 0.01)):
        a = act_from_rows([p.row], [(0, 0)])
        if i == 0: a['l2'] = kind; a['l2_hand'] = h; a['l2_args'][0, :len(args)] = args
        S = contract.build_senses(w, w.clock.tick, -1); C = b.act(a, S)
        rows, G, wraps, _, why = contract.unpack_cmds(C.copy(), int(S['tick'][0])); assert why[0] is None, why
        for hh, g in enumerate(G[0]):
            if g == 1: w.core.grip(0, hh)
            elif g == 2: w.core.release(0, hh)
        t = contract.unpack_throw(C)[0]
        if t[0] > 0: w.throw(0, int(t[0]) - 1, t[1:])                    # 던지기 놓기(A 명령, A166)
        if wraps[0] is not None:
            for hh in (1, 0):
                if w.wrap(0, hh, wraps[0][:3], int(wraps[0][3]), float(wraps[0][4])) is not None: break
        w.control_tick(rows)
        if on_tick is not None and on_tick(): return True
        if b.l2.run[0] is None: break
    p.hold(h); return False


def test_bm4_execution_noise_scatter():
    hand0 = np.array([0.3, -0.2, 0.2]); tgt = np.array([0.45, -0.2, -0.1]); d = np.linalg.norm(tgt - hand0)
    args = [*tgt, 0, 0, -1, 4.0, 0.3, 0, 0, 0]; E = []; V = []
    for s in range(1000):
        rng = np.random.Generator(np.random.Philox(key=[0, 100], counter=[0, s, 0, 0]))
        segs, _ = L2.plan(L2.SWING, args, hand0, np.array([1.0, 0, 0, 0]), rng)
        start = segs[0][3]; E.append(start - (tgt - [0, 0, 0.3])); V.append(segs[2][4])
    sd = np.std(E, 0); want = 0.005 + 0.02 * d
    assert np.all(np.abs(sd / want - 1) <= 0.2), (sd, want)
    assert abs(np.std(V) / 4.0 / 0.05 - 1) <= 0.2, np.std(V)


def test_swing_knaps_core():
    from origo.experiments import exp01
    sc = exp01.build(); w = sc['world']; b = BBody(1, motor_noise=False); n0 = len(w.objects)
    hb, cb = w.objects[sc['ham']]['body'], w.objects[sc['core']]['body']; first = None
    for t in range(10):
        V, _ = w.mesh_world(sc['core']); c = V.mean(0); tgt = np.array([V[:, 0].max() - 0.012, c[1], V[:, 2].max()])
        tool = in_hand(w, lowest_point(w, sc['ham'])); hit = []
        def watch():
            for r in (np.concatenate(w.events['impact']) if w.events['impact'] else []):
                if not hit and {int(r[2]), int(r[3])} == {hb, cb}: hit.append((float(r[10]), r[4:7].copy()))
        b_do(sc, b, L2.SWING, [*body(w, tgt), *body_dir(w, [0, 0, -1]), 5.0, 0.0, *tool], on_tick=lambda: (watch(), False)[1])
        if first is None and hit: first = (hit[0], tgt)
        if any(w.objects[o]['material'] == 'flint' and w.objects[o]['body'] is not None for o in range(n0, len(w.objects))): break
        step(sc, sc['puppet'].wait(1.0))
    (v, pt), tgt = first
    assert abs(v / 5.0 - 1) <= 0.2 and np.linalg.norm(pt - tgt) <= 0.02, (v, pt, tgt)
    assert any(w.objects[o]['material'] == 'flint' and w.objects[o]['body'] is not None for o in range(n0, len(w.objects))), 'no flake in 10'
    w.ledger.check_closed()


def test_press_hollows_clay():
    from origo.experiments import exp05
    sc = exp05.build(); w, p = sc['world'], sc['puppet']; b = BBody(1, motor_noise=False)
    x, q, _ = p.hand_pose(1); step(sc, p.goto(1, [max(x[0], 0.15), x[1], exp05.TOP + 0.30], q=q, T=0.8))
    for _ in range(12):
        o = exp05.pot(w); st = w.clay.p[o]
        if st['d'] >= 0.04: break
        R_, xo = w.body_frame(o); floor = xo + R_ @ [0, 0, st['H'] - st['d']]
        b_do(sc, b, L2.PRESS, [*body(w, floor), 0, 0, 0, 105.0, 0.6, 1, *in_hand(w, lowest_point(w, sc['pestle']))])
    o = exp05.pot(w)
    assert w.clay.p[o]['d'] > 0.035, w.clay.p[o]['d']
    assert p.held(1) == w.objects[sc['pestle']]['body']
    w.ledger.check_closed()


def test_rub_makes_ember():
    from origo.experiments import exp03
    from origo.i_interface.puppet import qmul, axis_angle
    sc = exp03.build(); w, p = sc['world'], sc['puppet']; rec = {}; b = BBody(1, motor_noise=False)
    step(sc, exp03.grip_end(sc, rec)); assert rec['gripped']
    x, q, _ = p.hand_pose(1); step(sc, p.goto(1, x + [0, 0, 0.12], q=q, T=0.6))
    x, q, _ = p.hand_pose(1); step(sc, p.goto(1, x, q=qmul(axis_angle([0, 1, 0], 0.6), q), T=0.8))
    Vh, _ = w.mesh_world(sc['hearth']); target = np.array([exp03.HEARTH_AT[0], exp03.HEARTH_AT[1], Vh[:, 2].max()])
    got = b_do(sc, b, L2.PRESS, [*body(w, target), *body_dir(w, [0.04, 0, 0]), 30.0, 0.8, 75, *in_hand(w, exp03.tip(w, sc['stick']))],
               on_tick=lambda: exp03.burning(w, sc['stick']))
    assert got, 'no ember in 60 s'
    w.ledger.check_closed()


def test_wrap_binds():
    from origo.experiments import exp11, exp01
    from origo.i_interface.puppet import qmul, axis_angle
    sc = exp11.build(); w, p = sc['world'], sc['puppet']; rec = {}; b = BBody(1, motor_noise=False)
    step(sc, exp01.route(p, (exp11.BENCH[0] - 0.22, exp11.HANDLE_AT[1] + 0.22, 0.0)))
    step(sc, exp01.pick(sc, rec, sc['cord'], h=1)); assert rec['picked']
    x, q, _ = p.hand_pose(1); step(sc, p.goto(1, x + [0, 0, 0.1], q=q, T=0.5))
    Vb, _ = w.mesh_world(sc['blade']); Vh, _ = w.mesh_world(sc['handle'])
    P = np.array([(Vb[:, 0].min() + Vh[:, 0].max()) / 2, exp11.HANDLE_AT[1], Vh[:, 2].max()])
    q = qmul(axis_angle([0, 0, 1], np.pi / 2), q); step(sc, p.goto(1, P + [0, 0, 0.12], q=q, T=1.0))
    Vc, _ = w.mesh_world(sc['cord']); x, q, _ = p.hand_pose(1); gap = Vc[:, 2].min() - (Vb[:, 2].max() + 0.002)
    step(sc, p.goto(1, x - [0, 0, gap], q=q, T=0.6))
    n0 = len(w.bindings)
    b_do(sc, b, L2.WRAP, [*in_hand(w, P), sc['turns'], sc['pull']])
    assert len(w.bindings) == n0 + 1, w.bindings
    w.ledger.check_closed()


def test_throw_lands_near_target():
    from origo.experiments import exp07, exp01
    sc = exp07.build(); w, p = sc['world'], sc['puppet']; rec = {}; b = BBody(1, motor_noise=False)
    for st in sc['stones']:                                          # EXP07 사냥처럼 못 쥔 돌은 건너뛴다(장면 준비)
        step(sc, exp01.pick(sc, rec, st, h=1))
        if rec['picked']: break
    assert rec['picked']
    x, q, _ = p.hand_pose(1); step(sc, p.goto(1, [0.2, x[1], exp07.TOP + 0.35], q=q, T=0.6))
    hp = exp07.hare_pos(w, sc['hare']); tgt = np.array([hp[0], hp[1], exp07.TOP + 0.05])
    sb = w.objects[st]['body']; X = w.core.poses64(np.array([sb], np.uint32))[0, :3]
    R = np.array([0.38, X[1], exp07.TOP + 0.30]); d = launch_dir(R, tgt, 6.0); land = []
    def watch():
        Y = w.core.poses64(np.array([sb], np.uint32))[0]
        if not land and p.held(1) is None and Y[2] < exp07.TOP + 0.04 + 0.025 and Y[9] < 0: land.append(Y[:2].copy())
        return False
    b_do(sc, b, L2.THROW, [*body(w, R), *body_dir(w, d), 6.0, 0.25, *in_hand(w, X)], on_tick=watch)
    for _ in range(150):
        if land: break
        w.control_tick(p.row[None]); watch()
    assert p.held(1) is None and land, (p.held(1), land)
    assert np.linalg.norm(land[0] - tgt[:2]) <= 0.4, (land[0], tgt)


def test_throw_releases_on_position():
    d = np.array([1.0, 0.0, 0.0]); R = np.array([0.4, -0.2, 0.3]); args = [*R, *d, 10.0, 0.4, 0, 0, 0] + [0] * 5; q = np.array([1.0, 0, 0, 0])
    def go(path):
        l2 = L2.L2(1, noise=False); l2.start(0, L2.THROW, 1, args, R - 0.4 * d, q, 0); fired, ffs = [], []
        for i in range(200):
            out = l2.step(0, path(i), q)
            if out is None: break
            fired.append('release' in out[4]); ffs.append(out[5])
        return np.nonzero(fired)[0], ffs
    t0 = 90                                                            # 0.9 s 뒤(최소 저크 0.6 + 멈춤 0.3) 일정 가속이 시작한다
    s = {t0 + 1: -0.15, t0 + 2: -0.08, t0 + 3: -0.02}                   # 어림 −0.10, −0.01(아직) → +0.04(지난다: 놓는다), 그 뒤는 지나간 자리
    rel, ffs = go(lambda i: R + d * s.get(i, -0.2 if i <= t0 else 0.05 * (i - t0 - 3)))
    assert list(rel) == [t0 + 3], rel
    a = 10.0 ** 2 / (2 * 0.4); assert np.allclose(ffs[t0], 1.5 * a * d)   # 가속 구간의 앞먹임 힘
    rel, _ = go(lambda i: R - d * 0.3)                                 # 손이 놓는 점에 못 미친다: 등속 끝(0.9 + 가속 0.08 + 0.07 − 한 틱)에
    assert list(rel) == [int(round((0.9 + 0.08 + 0.07 - 0.01) / 0.01))], rel
