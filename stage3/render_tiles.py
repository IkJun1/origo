"""3단계 측정(버리는 코드): 잠든 물체를 렌더 쪽에서 묶어 그릴 때 묶음 단위와 다시 만드는 비용.
stage2 K2의 렌더 전용 장면(P03 지형 + 잠든 상자 5,000 + 움직이는 200 + 개체 8명, 카메라 8대 128², CUDA 읽기)에서
 none  : 묶지 않음
 tileN : 잠든 상자를 x·y 격자 타일로 나눠 타일마다 정적 메시 하나(N = 1, 16, 64)
의 렌더 처리량(장/초)과, 타일 하나를 다시 만드는 비용(상자 꼭짓점 생성 + 렌더 형상 교체 + 다음 프레임)을 잰다.
실행: ws-s2-sapien python."""
import os, sys, time, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..')
sys.argv = ['k2', 'one', 'cuda', '8', '1', 'none']
sys.path.insert(0, os.path.join(ROOT, 'stage2', 'jolt', 'pybind'))
import k2_render_combo as k2

sapien, scene, moving, cams, used_mib = k2.build_render()
ents = [e for e in scene.entities if e.find_component_by_type(sapien.render.RenderBodyComponent) is not None]
sleepers = ents[1:5001]
half = np.array([e.find_component_by_type(sapien.render.RenderBodyComponent).render_shapes[0].half_size for e in sleepers], np.float32)
pos = np.array([e.pose.p for e in sleepers], np.float32)
grey = sapien.render.RenderMaterial(base_color=[0.5, 0.45, 0.4, 1])
CORN = np.array([[sx, sy, sz] for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)], np.float32)
FACES = np.array([[0, 2, 1], [1, 2, 3], [4, 5, 6], [5, 7, 6], [0, 1, 4], [1, 5, 4], [2, 6, 3], [3, 6, 7], [0, 4, 2], [2, 4, 6], [1, 3, 5], [3, 7, 5]], np.uint32)


def tile_entity(idx):
    V = (pos[idx, None, :] + half[idx, None, :] * CORN[None]).reshape(-1, 3)
    F = (FACES[None] + 8 * np.arange(len(idx), dtype=np.uint32)[:, None, None]).reshape(-1, 3)
    N = (CORN / np.sqrt(3)).astype(np.float32); N = np.tile(N, (len(idx), 1))
    rb = sapien.render.RenderBodyComponent(); rb.attach(sapien.render.RenderShapeTriangleMesh(V, F, N, np.zeros((len(V), 2), np.float32), grey))
    e = sapien.Entity(); e.add_component(rb); scene.add_entity(e); return e


def fps(sec=4.0):
    P = np.array([np.concatenate([e.pose.p, e.pose.q]) for e in moving], np.float32)
    k2.render(sapien, scene, moving, cams, P); n = 0; t0 = time.perf_counter()
    while time.perf_counter() - t0 < sec:
        k2.render(sapien, scene, moving, cams, P); n += len(cams)
    return n / (time.perf_counter() - t0)


rows = [dict(mode='none', tiles=0, fps=fps())]
for e in sleepers: scene.remove_entity(e)
for nt in [1, 16, 64]:
    g = int(round(np.sqrt(nt))); cell = 120.0 / g
    key = np.clip(((pos[:, 0] + 60) // cell).astype(int), 0, g - 1) * g + np.clip(((pos[:, 1] + 60) // cell).astype(int), 0, g - 1)
    groups = [np.nonzero(key == k)[0] for k in range(g * g)]
    tiles = [tile_entity(ix) for ix in groups]
    f = fps()
    # 한 타일 다시 만들기(물체 하나가 깨거나 잠들 때): 가장 큰 타일
    big = int(np.argmax([len(ix) for ix in groups])); t_build = []; t_frame = []
    P = np.array([np.concatenate([e.pose.p, e.pose.q]) for e in moving], np.float32)
    for _ in range(10):
        a = time.perf_counter(); scene.remove_entity(tiles[big]); tiles[big] = tile_entity(groups[big]); b = time.perf_counter()
        k2.render(sapien, scene, moving, cams, P); c = time.perf_counter()
        t_build.append(b - a); t_frame.append(c - b)
    rows.append(dict(mode=f'tile{nt}', tiles=nt, boxes_in_biggest=len(groups[big]), fps=f, ms_rebuild_tile=float(np.median(t_build)) * 1e3,
                     ms_next_frame_8cams=float(np.median(t_frame)) * 1e3, gpu_proc_mib=used_mib()[0]))
    for t in tiles: scene.remove_entity(t)
for r in rows: print(json.dumps(r))
json.dump(dict(meta=dict(engine='sapien 3.0.3 render-only', cams=8, res=128, read='cuda'), rows=rows), open(os.path.join(HERE, 'results', 'render_tiles.json'), 'w'), indent=1)
