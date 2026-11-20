"""Jolt를 Python에서 부를 때의 오버헤드: P03의 지형 + 잠든 5,000 + 깨어 있는 200(개체 제외)을 jolt_mini로 만들고,
매 스텝 step() + contacts()(충격량 포함 numpy) + poses(깨어 있는 200)를 부른다. 바인딩 안의 스텝 시간과 Python 쪽 벽시계를 비교한다."""
import os, sys, time, json
sys.path.insert(0, sys.argv[1]); sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))
import numpy as np
import jolt_mini
from scenes import *

rows = []
for dt, th in [(0.002, 1), (0.002, 8), (0.001, 8)]:
    w = jolt_mini.World(dt, th)
    xs, H = terrain_grid(); n = TER_N
    w.add_heightfield(np.ascontiguousarray(H[::-1].astype(np.float32)).ravel(), n, float(xs[1] - xs[0]), MU)
    sl = [w.add_box(np.array(h, np.float32), np.array(p, float), RHO, MU, True) for h, p in p03_sleeping()]
    hulls = {}
    for line in open(os.path.join(os.path.dirname(__file__), '..', 'inputs', 'p03_awake.txt')):
        r = [float(x) for x in line.split()]; hulls[len(hulls)] = r
    aw = []
    for i, r in hulls.items():
        kind, p = int(r[0]), np.array(r[2:5])
        if kind == 0: aw.append(w.add_hull(np.array(r[5:], np.float32).reshape(-1, 3), p, RHO, MU))
        else: aw.append(w.add_box(np.array(r[5:8] if kind == 1 else [r[6], r[5], r[5]], np.float32), p, RHO, MU, True))   # 막대는 상자로 대신
    for b in aw: w.set_allow_sleep(b, False)
    w.optimize()
    for b in sl: w.deactivate(b)
    ids = np.array(aw, np.uint32)
    for _ in range(int(1.0 / dt)): w.step()
    rng = np.random.default_rng(0)
    t_in0 = w.t_step; t0 = time.perf_counter(); n_pts = 0; nst = int(3.0 / dt)
    t_c = t_p = 0.0
    for i in range(nst):
        if i % int(0.25 / dt) == 0:
            for j in rng.choice(np.arange(8, 200), 10, replace=False): w.add_velocity(int(aw[j]), *rng.uniform(-1, 1, 2), 1.0)
        w.step()
        a = time.perf_counter(); c = w.contacts(); b = time.perf_counter(); P = w.poses(ids); e = time.perf_counter()
        t_c += b - a; t_p += e - b; n_pts += len(c)
    wall = time.perf_counter() - t0; t_in = w.t_step - t_in0
    t1 = time.perf_counter(); blob = w.save(); t2 = time.perf_counter(); ok = w.restore(blob); t3 = time.perf_counter()
    rows.append(dict(dt=dt, threads=th, ms_step_inside=t_in / nst * 1e3, ms_python_loop_total=wall / nst * 1e3, ms_contacts_numpy=t_c / nst * 1e3, ms_poses_numpy=t_p / nst * 1e3,
                     ms_overhead=(wall - t_in) / nst * 1e3, contact_points=n_pts / nst, rtf=3.0 / wall, save_ms=(t2 - t1) * 1e3, restore_ms=(t3 - t2) * 1e3, state_MB=len(blob) / 1e6, restore_ok=ok))
    print(json.dumps(rows[-1]))
os.makedirs(os.path.join(os.path.dirname(__file__), '..', '..', 'results', 'jolt'), exist_ok=True)
json.dump(dict(meta=dict(engine='jolt via pybind11 (jolt_mini)', note='no agents; sticks as boxes'), rows=rows), open(os.path.join(os.path.dirname(__file__), '..', '..', 'results', 'jolt', 'p03_python_binding.json'), 'w'), indent=1)
