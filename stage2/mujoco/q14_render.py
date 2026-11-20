"""질문 14: 카메라 8대(개체 머리 높이, 자유 카메라)가 P03 장면을 RGB로 렌더(EGL 오프스크린, CPU로 읽어 옴).
기준: 초당 960장 이상, A가 쓰는 GPU 메모리 <= 6 GB. 물리는 돌리지 않는다(렌더만)."""
import os
os.environ.setdefault('MUJOCO_GL', 'egl')
import runpy
from common import *
from scenes import *
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from gpu_mem import used_mib

sys.argv = ['p03_scene.py', '0.002', '0', '0.002']
g = runpy.run_path('p03_scene.py', run_name='p03')
m, d = g['m'], g['d']
base_proc, base_total = used_mib()
rows = []
for res in [128, 256]:
    m.vis.global_.offwidth = max(m.vis.global_.offwidth, res); m.vis.global_.offheight = max(m.vis.global_.offheight, res)
    r = mujoco.Renderer(m, res, res)
    cams = []
    for k, (ax, ay) in enumerate(AGENTS):
        c = mujoco.MjvCamera(); c.type = mujoco.mjtCamera.mjCAMERA_FREE
        c.lookat[:] = [ax * 2.0, ay * 2.0, 1.0]; c.distance = 3.0; c.azimuth = np.degrees(np.arctan2(ay, ax)) + 180; c.elevation = -10
        cams.append(c)
    for c in cams: r.update_scene(d, camera=c); r.render()     # 데우기
    n = 0; t0 = time.perf_counter(); t_upd = 0.0
    while time.perf_counter() - t0 < 5.0:
        for c in cams:
            ta = time.perf_counter(); r.update_scene(d, camera=c); t_upd += time.perf_counter() - ta
            img = r.render(); n += 1
    wall = time.perf_counter() - t0
    proc, total = used_mib()
    rows.append(dict(res=res, frames=n, fps=n / wall, ms_per_frame=wall / n * 1e3, ms_update_scene=t_upd / n * 1e3, gpu_proc_mib=proc, gpu_total_mib=total,
                     img_mean=float(img.mean()), ngeom=m.ngeom, ok=bool(n / wall >= 960 and proc <= 6144)))
    r.close()
save('q14_render', rows, criteria='>=960 frames/s, GPU memory <= 6 GB', backend='EGL')
