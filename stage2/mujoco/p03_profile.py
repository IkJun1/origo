"""P03 보충: MuJoCo 스텝 시간이 어디에 쓰이는가(mjData.timer), 잠든 물체 수를 바꾸면 어떻게 되는가. dt 2 ms, 1스레드, 모의 1초."""
import runpy, sys
from common import *
rows = []
for nsleep in [5000, 0]:
    import scenes
    orig = scenes.p03_sleeping
    scenes.p03_sleeping = (lambda n=nsleep, f=orig: (lambda *a, **k: f(n)))()
    sys.argv = ['p03_scene.py', '0.002', '0', '1.0']
    g = runpy.run_path('p03_scene.py', run_name='p03')
    m, d = g['m'], g['d']
    names = [n for n in mujoco.mjtTimer.__members__]
    tm = {n: d.timer[int(mujoco.mjtTimer.__members__[n])].duration / max(1, d.timer[int(mujoco.mjtTimer.__members__[n])].number) * 1e3 for n in names if not n.startswith('mjNTIMER')}
    rows.append(dict(sleepers=nsleep, ms_step=g['row']['ms_step'], timers_ms_per_call={k: v for k, v in tm.items() if v > 0.005}))
    scenes.p03_sleeping = orig
save('p03_profile', rows)
