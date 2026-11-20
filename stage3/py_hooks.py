"""3단계 측정(버리는 코드): 매 강체 스텝에 Python으로 무엇을 해도 되는가(Python/C++ 경계).
stage2 P03 바인딩 장면(지형 + 잠든 5,000 + 깨어 있는 200, 개체 제외, dt 2 ms, 8스레드)에서 스텝마다
 base  = step + contacts(numpy) + poses(200)
 vec   = base + 접촉 배열에 벡터 연산 몇 개(마찰 일 합, 구름 저항 크기 계산을 흉내)
 calls = vec + 몸체마다 바인딩 호출 200번(구름 저항 토크를 Python에서 몸체별로 거는 경우를 흉내: add_velocity로 대신)
의 스텝당 벽시계를 잰다. 실행: ws-s2-jolt python, 인자 = jolt_mini 빌드 폴더."""
import os, sys, time, json
sys.path.insert(0, sys.argv[1]); sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'stage2'))
import numpy as np
import jolt_mini
from scenes import *

dt, th = 0.002, 8
w = jolt_mini.World(dt, th)
xs, H = terrain_grid()
w.add_heightfield(np.ascontiguousarray(H[::-1].astype(np.float32)).ravel(), TER_N, float(xs[1] - xs[0]), MU)
sl = [w.add_box(np.array(h, np.float32), np.array(p, float), RHO, MU, True) for h, p in p03_sleeping()]
aw = []
for line in open(os.path.join(os.path.dirname(__file__), '..', 'stage2', 'jolt', 'inputs', 'p03_awake.txt')):
    r = [float(x) for x in line.split()]; kind, p = int(r[0]), np.array(r[2:5])
    aw.append(w.add_hull(np.array(r[5:], np.float32).reshape(-1, 3), p, RHO, MU) if kind == 0 else
              w.add_box(np.array(r[5:8] if kind == 1 else [r[6], r[5], r[5]], np.float32), p, RHO, MU, True))
for b in aw: w.set_allow_sleep(b, False)
w.optimize()
for b in sl: w.deactivate(b)
ids = np.array(aw, np.uint32)
for _ in range(int(1.0 / dt)): w.step()

rows = []
for mode in ['base', 'vec', 'calls', 'base']:
    nst = int(2.0 / dt); t_in0 = w.t_step; t0 = time.perf_counter(); acc = 0.0
    for i in range(nst):
        w.step(); c = w.contacts(); P = w.poses(ids)
        if mode != 'base':
            Jn, Jt = c[:, 6], c[:, 7]
            acc += float(Jt.sum()) * 1e-3                       # 마찰 일 흉내
            tau = 0.01 * Jn / dt * 0.05                          # 구름 저항 μ_r·N·r 흉내
            k = np.minimum(np.searchsorted(np.cumsum(np.ones(len(c))), np.arange(len(ids))), max(len(c) - 1, 0))
            _ = tau[k] if len(c) else tau
        if mode == 'calls':
            for b in aw: w.add_velocity(int(b), 0.0, 0.0, 0.0)
    wall = time.perf_counter() - t0; t_in = w.t_step - t_in0
    rows.append(dict(mode=mode, ms_per_step_wall=wall / nst * 1e3, ms_step_inside=t_in / nst * 1e3, ms_python=(wall - t_in) / nst * 1e3, rtf=nst * dt / wall))
    print(json.dumps(rows[-1]))
json.dump(dict(meta=dict(scene='stage2 P03 binding scene, dt 2 ms, 8 threads, tight_nocache'), rows=rows),
          open(os.path.join(os.path.dirname(__file__), 'results', 'py_hooks.json'), 'w'), indent=1)
