"""질문 14: 카메라 8대(개체 머리 높이)가 P03 장면을 RGB로 렌더(SAPIEN 기본 래스터라이저, Vulkan).
SAPIEN 물리 장면(p03_scene.py)에는 시각 형상이 없어 같은 배치의 시각 전용 장면을 만든다(지형 메시, 상자 5,000개, 돌·조각·막대 200개, 개체 8명의 몸통·팔·손).
기준: 초당 960장 이상, GPU 메모리 <= 6 GB. 읽기 방식 두 가지: get_picture(CPU로 복사), get_picture_cuda(GPU에 둠)."""
from common import *
from scenes import *
from gpu_mem import used_mib
import manifold3d as m3

scene = sapien.Scene()
scene.set_ambient_light([0.3, 0.3, 0.3]); scene.add_directional_light([0.3, 0.2, -1], [1, 1, 1], shadow=False)
xs, H = terrain_grid()
X, Y = np.meshgrid(xs, xs)
V = np.stack([X.ravel(), Y.ravel(), H.ravel()], 1).astype(np.float32)
N = TER_N
T = np.array([t for j in range(N - 1) for i in range(N - 1) for t in ([j * N + i, j * N + i + 1, (j + 1) * N + i + 1], [j * N + i, (j + 1) * N + i + 1, (j + 1) * N + i])], np.uint32)
import trimesh
nrm = trimesh.Trimesh(V, T, process=False).vertex_normals.astype(np.float32)
grey = sapien.render.RenderMaterial(base_color=[0.5, 0.45, 0.4, 1])


def add_visual(shape, pose):
    rb = sapien.render.RenderBodyComponent(); rb.attach(shape)
    e = sapien.Entity(); e.add_component(rb); e.set_pose(pose); scene.add_entity(e)


add_visual(sapien.render.RenderShapeTriangleMesh(V, T, nrm, np.zeros((len(V), 2), np.float32), grey), sapien.Pose())
for h, p in p03_sleeping():
    add_visual(sapien.render.RenderShapeBox(np.array(h, np.float32), grey), sapien.Pose(p))
for i, (kind, sz, p) in enumerate(p03_awake()):
    if kind == 'stone':
        tm_ = trimesh.convex.convex_hull(np.array(stone_points(sz[0], sz[1], 24)))
        sh = sapien.render.RenderShapeTriangleMesh(tm_.vertices.astype(np.float32), tm_.faces.astype(np.uint32), tm_.vertex_normals.astype(np.float32), np.zeros((len(tm_.vertices), 2), np.float32), grey)
    elif kind == 'frag': sh = sapien.render.RenderShapeBox(np.array(sz, np.float32), grey)
    else: sh = sapien.render.RenderShapeCapsule(sz[0], sz[1], grey)
    add_visual(sh, sapien.Pose(p))
for k, (ax, ay) in enumerate(AGENTS):
    add_visual(sapien.render.RenderShapeCapsule(0.18, 0.5, grey), sapien.Pose([ax, ay, 0.9], [0.7071068, 0, -0.7071068, 0]))
    for side in (-1, 1):
        add_visual(sapien.render.RenderShapeCapsule(0.04, 0.15, grey), sapien.Pose([ax, ay + 0.22 * side, 1.2], [0.7071068, 0, -0.7071068, 0]))
        add_visual(sapien.render.RenderShapeCapsule(0.035, 0.135, grey), sapien.Pose([ax, ay + 0.22 * side, 0.92], [0.7071068, 0, -0.7071068, 0]))
        add_visual(sapien.render.RenderShapeBox(np.array(ARM['hand'], np.float32), grey), sapien.Pose([ax, ay + 0.22 * side, 0.7]))
base = used_mib()
rows = []
for res in [128, 256]:
    cams = []
    for k, (ax, ay) in enumerate(AGENTS):
        c = scene.add_camera(f'c{res}_{k}', res, res, 1.2, 0.05, 100.0)
        yaw = np.arctan2(ay, ax)     # 바깥을 본다
        c.set_local_pose(sapien.Pose([ax, ay, 1.6], [np.cos(yaw / 2), 0, 0, np.sin(yaw / 2)]))
        cams.append(c)
    for mode in ['cpu', 'cuda']:
        scene.update_render()
        for c in cams: c.take_picture(); (c.get_picture('Color') if mode == 'cpu' else c.get_picture_cuda('Color'))
        n = 0; t0 = time.perf_counter()
        while time.perf_counter() - t0 < 5.0:
            scene.update_render()          # 물체 자세를 렌더러에 옮김(물체가 움직일 때마다 필요)
            for c in cams: c.take_picture()
            for c in cams:
                img = c.get_picture('Color') if mode == 'cpu' else c.get_picture_cuda('Color')
            n += len(cams)
        wall = time.perf_counter() - t0
        proc, total = used_mib()
        rows.append(dict(res=res, readback=mode, frames=n, fps=n / wall, ms_per_frame=wall / n * 1e3, gpu_proc_mib=proc, gpu_total_mib=total,
                         gpu_total_before_mib=base[1], ok=bool(n / wall >= 960 and proc <= 6144)))
    for c in cams: scene.remove_camera(c)
save('q14_render', rows, criteria='>=960 frames/s, GPU memory <= 6 GB', renderer='SAPIEN default rasterizer (Vulkan)')
