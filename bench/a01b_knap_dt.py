"""12절 1(EXP01 다시 보기): EXP01 장면(작업대 위 몸돌을 쥔 망치돌로 침)에서 dt 0.5·1·2 ms의 결과가 같은가.
돌리기 전에 적은 기준(2026-11-21): dt 2 ms가 dt 1 ms에 대해
  맞은 점 차이 ≤ 몸돌 최대 치수의 10%, 접근 속도 차이 ≤ 10%(P 위치·속도), 쥐기 유지·놓침 판정 같음, 깨짐 여부 같음.
  조각 부피와 쥐기 창 평균 힘은 적기만 한다(맞은 점의 작은 차이를 키우므로 판정에 쓰지 않는다).
dt를 바꾸려고 코어를 감싸 한 틱(2 ms)에 코어 스텝을 2 ms/dt번 돈다(측정 전용).
실행: ~/micromamba/envs/ws-a/bin/python bench/a01b_knap_dt.py  (결과 bench/out/a01b_knap_dt.json)"""
import json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'src'))
from origo import _core
from origo.w_world import world as wm
from origo.experiments import exp01
from origo.s_solids.section import max_dim


class Core:
    """코어 감싸기: advance(n)을 n × r 스텝으로, 사건 틱은 2 ms 틱으로 되돌린다."""
    def __init__(self, c, r): self.c, self.r = c, r
    def __getattr__(self, k): return getattr(self.c, k)
    def advance(self, n):
        d = self.c.advance(n * self.r)
        for key, cols in (('impact', (0, 1)), ('start', (0,)), ('release', (0,)), ('end', (0, 1))):
            if len(d[key]): d[key][:, list(cols)] = np.floor(d[key][:, list(cols)] / self.r)
        return d


def run(dt, speed, window=None, inset=0.012):
    orig = _core.World
    _core.World = lambda _dt, threads, mb=16384: orig(dt, threads, mb)
    try: sc = exp01.build(seed=0)
    finally: _core.World = orig
    w = sc['world']
    if window: w.core.set_params(dict(grip_window=window))
    if dt != 0.002: w.core = Core(w.core, int(round(0.002 / dt)))
    rec = dict(win_N=[], win_Nm=[])
    def on_tick():
        g = w.core.grip_info()[0, 1]
        if g[0]: rec['win_N'].append(float(np.linalg.norm(g[1:4]))); rec['win_Nm'].append(float(np.linalg.norm(g[4:7])))
    res = {}; exp01.step(sc, exp01.knap(sc, res, speed=speed, inset=inset, on_tick=on_tick))
    core0 = sc['core_dim']
    flakes = [o for o in res['pieces'] if o != sc['core']]
    return dict(dt=dt, speed=speed, inset=inset, window=window or 0.010, v_n=res['v_n'], hit=res['hit'], E=res['E'], released=res['released'], broke=bool(flakes),
                flake_cm3=[w.ledger[('object', o)] / 2600 * 1e6 for o in flakes], flake_dim_cm=[max_dim(w.geom.get(o)['V']) * 100 for o in flakes],
                win10_N_max=max(rec['win_N'] or [0]), win10_Nm_max=max(rec['win_Nm'] or [0]), core_dim=core0)


def sweep(window):
    """타격 위치(모서리 안쪽 6~18 mm) × 속도 3·5 m/s에서 dt 1·2 ms의 깨짐 비율과 맞은 점 흩어짐."""
    out = []
    for dt in (0.001, 0.002):
        rs = [run(dt, sp, window, ins) for sp in (3.0, 5.0) for ins in (0.006, 0.009, 0.012, 0.015, 0.018)]
        out.append(dict(dt=dt, broke=sum(r['broke'] for r in rs), n=len(rs), released=sum(r['released'] for r in rs),
                        hit=[r['hit'] for r in rs]))
        print(json.dumps(out[-1]))
    return out


if __name__ == '__main__':
    if sys.argv[1:2] == ['sweep']:
        json.dump(sweep(float(sys.argv[2])), open(os.path.join(HERE, 'out', 'a01b_knap_sweep.json'), 'w'), indent=1); sys.exit()
    rows = []
    windows = [float(x) for x in sys.argv[1:]] or [0.010]
    for window in windows:
        for speed in (3.0, 5.0):
            for dt in (0.0005, 0.001, 0.002):
                r = run(dt, speed, window); rows.append(r); print(json.dumps({k: r[k] for k in ('dt', 'speed', 'window', 'v_n', 'E', 'released', 'broke', 'flake_dim_cm')}))
    for speed in (3.0, 5.0):
      for window in windows:
        a = next(r for r in rows if r.get('dt') == 0.001 and r['speed'] == speed and r['window'] == window); b = next(r for r in rows if r.get('dt') == 0.002 and r['speed'] == speed and r['window'] == window)
        ok = dict(hit=bool(np.linalg.norm(np.subtract(a['hit'], b['hit'])) <= 0.1 * a['core_dim']), v=bool(abs(b['v_n'] - a['v_n']) <= 0.1 * a['v_n']),
                  grip=a['released'] == b['released'], broke=a['broke'] == b['broke'])
        print('window', window, 'speed', speed, 'dt2 vs dt1', ok)
        rows.append(dict(speed=speed, window=window, compare=ok))
    os.makedirs(os.path.join(HERE, 'out'), exist_ok=True)
    json.dump(rows, open(os.path.join(HERE, 'out', 'a01b_knap_dt.json'), 'w'), indent=1)
