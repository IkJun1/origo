"""12절 1 확인: 쥔 망치돌로 받침돌(정적)·몸돌(왼손이 쥠)을 칠 때 dt 1 ms와 2 ms의 결과가 같은가. 실제 코어(손 PD, 10 ms 창 쥐기 판정)를 쓴다.
스텝마다 쥐기 창 평균 힘·토크, 망치–대상 접촉 사건(두 번 맞음), 망치 되튐 속도, 손 힘 포화를 적는다. 상한은 7.3절(300 N, 15 N·m).
실행: ~/micromamba/envs/ws-a/bin/python bench/a01_strike_dt.py  (결과 bench/out/a01_strike_dt.json)"""
import json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'src'))
from origo import _core
from origo.k_mech import agents as ka
from origo.m_matter.geometry import hull_mesh, mesh_mass_props
from origo.i_interface import body_spec as bs

RHO = 2650.0


def stone(core, pts, pos, static=False, layer=ka.L_MOVING):
    h = hull_mesh(pts); m, com, I = mesh_mass_props(h.vertices, h.faces, RHO)
    return core.add_body(ka.HULL, np.concatenate([[0.0], h.vertices.ravel()]).astype(np.float32), np.asarray(pos, float), np.array([1, 0, 0, 0], np.float32),
                         ka.STATIC if static else ka.DYNAMIC, ka.L_STATIC if static else layer, 0.5, 0.1, 0.02, float(m), I.astype(np.float32), False, False, -1, True), m


def P(core, b):
    return core.poses64(np.array([b], np.uint32))[0]


def scene(dt, target_kind, limits):
    core = _core.World(dt, 1, 256)
    core.set_params({**bs.DRIVE, **({} if limits else dict(grip_F=1e9, grip_T=1e9))})
    core.add_body(ka.BOX, np.array([5, 5, 0.5, 0], np.float32), np.array([0, 0, -0.5]), np.array([1, 0, 0, 0], np.float32), ka.STATIC, ka.L_STATIC, 0.5, 0, 0.02, 0, np.zeros(9, np.float32), False, False, -1, False)
    k, ids = ka.add_agent(core, 0, 0, 0); core.set_vmax(k, 0.0)
    rng = np.random.default_rng(11)
    hand = P(core, ids['hand'][1]); hp = rng.normal(0, 0.025, (16, 3)); hp[:, 2] -= hp[:, 2].max()
    ham, m_ham = stone(core, hp, hand[:3] + [0, 0, -bs.HAND['half'][2] - 0.001]); core.grip(k, 1)
    if target_kind == 'anvil':
        core.add_body(ka.BOX, np.array([0.12, 0.12, 0.3, 0.002], np.float32), np.array([0.34, -0.22, 0.3]), np.array([1, 0, 0, 0], np.float32), ka.STATIC, ka.L_STATIC, 0.5, 0, 0.02, 0, np.zeros(9, np.float32), False, False, -1, False)
        ap = rng.normal(0, 0.04, (16, 3)); ap[:, 2] -= ap[:, 2].min()
        tgt, _ = stone(core, ap, [0.34, -0.22, 0.6], static=True)   # 윗면 약 0.68 m: 팔(어깨에서 0.65 m)이 닿는 높이
    else:                                                   # 몸돌: 왼손이 쥔다(왼손 손바닥 아래)
        lh = P(core, ids['hand'][0]); cp = rng.normal(0, 0.035, (20, 3)); cp[:, 2] -= cp[:, 2].max()
        tgt, _ = stone(core, cp, lh[:3] + [0, 0, -bs.HAND['half'][2] - 0.001]); core.grip(k, 0)
    return core, k, ids, ham, tgt


def strike(dt, target_kind, speed, angle, limits=True):
    core, k, ids, ham, tgt = scene(dt, target_kind, limits)
    tz = bs.TORSO['z']; d = np.array([np.sin(angle), 0, -np.cos(angle)])
    L0 = np.array([0.32, 0.05, 0.0]) if target_kind == 'knap' else np.array([0.2, 0.25, -0.1]); R0 = np.array([0.30, -0.22, 0.05])
    def cmd(xr, vr, xl=L0):
        r = np.zeros((1, 31), np.float32); r[0, 3:6] = xl; r[0, 6:9] = xr; r[0, 9:17] = [1, 0, 0, 0, 1, 0, 0, 0]; r[0, 20:23] = vr; r[0, 23:25] = 1; return r
    n_ctl = lambda t: int(round(t / (5 * 0.002)))           # 명령은 10 ms 제어 틱마다(dt와 무관)
    steps_per_ctl = int(round(0.010 / dt))
    for _ in range(n_ctl(1.2)): core.set_commands(cmd(R0, np.zeros(3), L0)); core.advance(steps_per_ctl)
    # 망치 맨 아래점과 대상 맨 위점(세계)
    def lowest(b):
        T = core.triangles(b).reshape(-1, 3); X = P(core, b); q = X[3:7]
        w, x, y, z = q; R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)], [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)], [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])
        return T @ R.T + X[:3]
    hp = lowest(ham); low = hp[np.argmin(hp[:, 2])]; tp = lowest(tgt); top = tp[np.argmax(tp[:, 2])]
    off = low - P(core, ids['hand'][1])[:3]
    RUN, ACC = 0.30, 0.12; t_acc = 2 * ACC / speed; T_SW = t_acc + (RUN - ACC) / speed + 0.05 / speed
    start = top - off - d * RUN - [0, 0, tz]; frm = P(core, ids['hand'][1])[:3] - [0, 0, tz]
    for i in range(n_ctl(0.6)):
        core.set_commands(cmd(frm + (start - frm) * min(1.0, (i + 1) / n_ctl(0.48)), np.zeros(3))); core.advance(steps_per_ctl)
    rec = dict(win_N=[], win_Nm=[], hits=0, rebound=0.0, sat=0, released=False, t_first_hit=None, v_impact=None)
    t = 0.0; hit_seen = False
    while t < T_SW + 0.3:
        if t < T_SW:
            tau = t; sd, sv = (0.5 * speed / t_acc * tau * tau, speed / t_acc * tau) if tau < t_acc else (ACC + speed * (tau - t_acc), speed)
            x, v = start + d * sd, d * sv
        else: x, v = start + d * (RUN + 0.05), np.zeros(3)
        core.set_commands(cmd(x, v))
        for _ in range(steps_per_ctl):                     # 한 스텝씩 돌려 창 평균을 스텝마다 읽는다
            r = core.advance(1)
            gi = core.grip_info()[k, 1]
            if gi[0]: rec['win_N'].append(float(np.linalg.norm(gi[1:4]))); rec['win_Nm'].append(float(np.linalg.norm(gi[4:7])))
            for e in r['start']:
                if {int(e[1]), int(e[2])} == {ham, tgt}:
                    rec['hits'] += 1; hit_seen = True; rec['t_first_hit'] = rec['t_first_hit'] or t
                    if rec['v_impact'] is None: rec['v_impact'] = float(e[9])
            if len(r['release']): rec['released'] = True
            rec['sat'] += int(r['sat'][k, 1])
            if hit_seen: rec['rebound'] = max(rec['rebound'], float(-P(core, ham)[7:10] @ d))
        t += 0.010
    return dict(dt=dt, target=target_kind, speed=speed, angle=angle, limits=limits, win10_N_max=max(rec['win_N'] or [0]), win10_Nm_max=max(rec['win_Nm'] or [0]),
                contact_starts=rec['hits'], v_impact=rec['v_impact'], rebound_mps=rec['rebound'], sat_steps=rec['sat'], sat_ms=rec['sat'] * dt * 1e3, released=rec['released'])


if __name__ == '__main__':
    rows = []
    for tk in ('anvil', 'knap'):
        for sp, an in ((3.0, 0.0), (5.0, 0.4)):
            for dt in (0.0005, 0.001, 0.002):
                for lim in (False, True):
                    r = strike(dt, tk, sp, an, lim); rows.append(r); print(json.dumps(r))
    os.makedirs(os.path.join(HERE, 'out'), exist_ok=True)
    json.dump(rows, open(os.path.join(HERE, 'out', 'a01_strike_dt.json'), 'w'), indent=1)
