"""K2(1.5절): Jolt 물리 + SAPIEN 렌더(렌더 전용). P03의 지형 + 물체 5,200개(개체 제외), dt 2 ms, 모의 1/30초마다 깨어 있는 200개의 자세를 넣고
카메라 8대(128²)로 렌더한다. 'one' = 한 프로세스, 'two' = 물리·렌더 두 프로세스(공유 메모리, 렌더가 한 프레임 넘게 밀리면 물리가 기다림).
실행: ws-s2-sapien의 python으로. 인자: 모드(one|two) 읽기(cpu|cuda) 물리스레드 모의초 jolt_mini경로"""
import os, sys, time, json
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
STAGE2 = os.path.abspath(os.path.join(HERE, '..', '..'))
MODE, READ, TH, SIM, JOLT = sys.argv[1], sys.argv[2], int(sys.argv[3]), float(sys.argv[4]), sys.argv[5]
DT, FPS, NCAM = 0.002, 30, 8


def build_jolt():
    sys.path.insert(0, JOLT); sys.path.insert(0, STAGE2)
    import jolt_mini
    from scenes import terrain_grid, TER_N, p03_sleeping, MU, RHO
    w = jolt_mini.World(DT, TH)
    xs, H = terrain_grid()
    w.add_heightfield(np.ascontiguousarray(H[::-1].astype(np.float32)).ravel(), TER_N, float(xs[1] - xs[0]), MU)
    sl = [w.add_box(np.array(h, np.float32), np.array(p, float), RHO, MU, True) for h, p in p03_sleeping()]
    aw = []
    for line in open(os.path.join(STAGE2, 'jolt', 'inputs', 'p03_awake.txt')):
        r = [float(x) for x in line.split()]; kind, p = int(r[0]), np.array(r[2:5])
        aw.append(w.add_hull(np.array(r[5:], np.float32).reshape(-1, 3), p, RHO, MU) if kind == 0 else
                  w.add_box(np.array(r[5:8] if kind == 1 else [r[6], r[5], r[5]], np.float32), p, RHO, MU, True))
    for b in aw: w.set_allow_sleep(b, False)
    w.optimize()
    for b in sl: w.deactivate(b)
    return w, np.array(aw, np.uint32)


def build_render(cam_ids=None):
    sys.path.insert(0, STAGE2); sys.path.insert(0, os.path.join(STAGE2, 'sapien'))
    ns = {'__file__': os.path.join(STAGE2, 'sapien', 'q14_render.py')}
    src = open(ns['__file__']).read().split('base = used_mib()')[0]
    cwd = os.getcwd(); os.chdir(os.path.join(STAGE2, 'sapien'))
    exec(src, ns)
    os.chdir(cwd)
    sapien, scene, AGENTS = ns['sapien'], ns['scene'], ns['AGENTS']
    ents = [e for e in scene.entities if e.find_component_by_type(sapien.render.RenderBodyComponent) is not None]
    moving = ents[1 + 5000: 1 + 5000 + 200]
    if os.environ.get('K2_MERGE_SLEEPERS'):     # 잠든 상자 5,000개를 정적 메시 하나로 합친다(그리기 호출 수의 영향 확인)
        import trimesh
        boxes = []
        for e in ents[1:5001]:
            sh = e.find_component_by_type(sapien.render.RenderBodyComponent).render_shapes[0]
            b = trimesh.creation.box(extents=2 * np.array(sh.half_size)); b.apply_translation(np.array(e.pose.p)); boxes.append(b)
            scene.remove_entity(e)
        m = trimesh.util.concatenate(boxes)
        grey = sapien.render.RenderMaterial(base_color=[0.5, 0.45, 0.4, 1])
        rb = sapien.render.RenderBodyComponent(); rb.attach(sapien.render.RenderShapeTriangleMesh(m.vertices.astype(np.float32), m.faces.astype(np.uint32), m.vertex_normals.astype(np.float32), np.zeros((len(m.vertices), 2), np.float32), grey))
        ent = sapien.Entity(); ent.add_component(rb); scene.add_entity(ent)
    cams = []
    for k, (ax, ay) in enumerate(AGENTS):
        if cam_ids is not None and k not in cam_ids: continue
        c = scene.add_camera(f'k{k}', 128, 128, 1.2, 0.05, 100.0); yaw = np.arctan2(ay, ax)
        c.set_local_pose(sapien.Pose([ax, ay, 1.6], [np.cos(yaw / 2), 0, 0, np.sin(yaw / 2)])); cams.append(c)
    return sapien, scene, moving, cams, ns['used_mib']


def render(sapien, scene, moving, cams, P):
    for e, row in zip(moving, P): e.set_pose(sapien.Pose(row[:3], row[3:]))
    scene.update_render()
    for c in cams: c.take_picture()
    out = None
    for c in cams: out = c.get_picture('Color') if READ == 'cpu' else c.get_picture_cuda('Color')
    return out


def one():
    w, ids = build_jolt()
    sapien, scene, moving, cams, used_mib = build_render()
    for _ in range(int(1.0 / DT)): w.step()
    nst = int(SIM / DT); t_phys = t_rend = 0.0; frames = 0; e_ok = True; last = -1
    t0 = time.perf_counter()
    for i in range(nst):
        a = time.perf_counter(); w.step(); t_phys += time.perf_counter() - a
        f = int((i + 1) * DT * FPS)
        if f != last:
            last = f; a = time.perf_counter()
            P = w.poses(ids); render(sapien, scene, moving, cams, P)
            if frames % 30 == 0:      # E: 렌더에 넣은 자세가 Jolt 자세와 같은가(단정밀도)
                got = np.array([np.concatenate([e.pose.p, e.pose.q]) for e in moving], np.float32)
                e_ok &= bool(np.array_equal(got, P))
            t_rend += time.perf_counter() - a; frames += 1
    wall = time.perf_counter() - t0
    proc, total = used_mib()
    return dict(mode='one', read=READ, threads=TH, sim_s=SIM, frames=frames, renders_x_cams=frames * NCAM, rtf=SIM / wall, ms_physics_per_sim_s=t_phys / SIM * 1e3,
                ms_render_per_sim_s=t_rend / SIM * 1e3, pose_bitwise_equal=e_ok, gpu_proc_mib=proc, gpu_total_mib=total, ok=bool(SIM / wall >= 4 and e_ok))


def render_proc(shm_name, cnt_name, n):
    from multiprocessing import shared_memory
    shm = shared_memory.SharedMemory(name=shm_name); cnt = shared_memory.SharedMemory(name=cnt_name)
    P = np.ndarray((n, 7), np.float32, buffer=shm.buf); C = np.ndarray((6,), np.int64, buffer=cnt.buf)   # 쓴, 렌더한, 끝, 준비, 가져간 프레임, GPU MiB
    sapien, scene, moving, cams, used_mib = build_render()
    C[3] = 1
    while not C[2]:
        if C[0] > C[4]:
            k = int(C[0]); Q = P.copy(); C[4] = k          # 가져갔다고 알린 뒤 렌더(물리는 다음 프레임을 계산해도 된다)
            render(sapien, scene, moving, cams, Q); C[1] = k
        else:
            time.sleep(0)
    C[5] = used_mib()[0]
    shm.close(); cnt.close()


def two():
    import multiprocessing as mp
    from multiprocessing import shared_memory
    w, ids = build_jolt()
    n = len(ids)
    shm = shared_memory.SharedMemory(create=True, size=n * 7 * 4); cnt = shared_memory.SharedMemory(create=True, size=6 * 8)
    P = np.ndarray((n, 7), np.float32, buffer=shm.buf); C = np.ndarray((6,), np.int64, buffer=cnt.buf); C[:] = [-1, -1, 0, 0, -1, 0]
    ctx = mp.get_context('spawn'); pr = ctx.Process(target=render_proc, args=(shm.name, cnt.name, n)); pr.start()
    while not C[3]: time.sleep(0.01)              # 렌더 장면 준비 대기
    for _ in range(int(1.0 / DT)): w.step()
    nst = int(SIM / DT); last = -1; waits = 0.0; t_phys = 0.0
    t0 = time.perf_counter()
    for i in range(nst):
        a = time.perf_counter(); w.step(); t_phys += time.perf_counter() - a
        f = int((i + 1) * DT * FPS)
        if f != last:
            last = f; a = time.perf_counter()
            while C[4] < C[0]: time.sleep(0)       # 앞 프레임을 렌더가 가져갈 때까지(한 프레임 겹침)
            waits += time.perf_counter() - a
            P[:] = w.poses(ids); C[0] = f
    while C[1] < C[0]: time.sleep(0)             # 마지막 프레임 렌더까지
    wall = time.perf_counter() - t0
    C[2] = 1; pr.join(60)
    gpu = int(C[5])
    shm.close(); shm.unlink(); cnt.close(); cnt.unlink()
    return dict(mode='two', read=READ, threads=TH, sim_s=SIM, frames=last + 1, renders_x_cams=(last + 1) * NCAM, rtf=SIM / wall, ms_physics_per_sim_s=t_phys / SIM * 1e3,
                ms_wait_for_render_per_sim_s=waits / SIM * 1e3, gpu_render_proc_mib=gpu, ok=bool(SIM / wall >= 4))


def render_proc_multi(shm_name, cnt_name, n, r, nrend):
    from multiprocessing import shared_memory
    shm = shared_memory.SharedMemory(name=shm_name); cnt = shared_memory.SharedMemory(name=cnt_name)
    P = np.ndarray((n, 7), np.float32, buffer=shm.buf); C = np.ndarray((3 + 3 * nrend,), np.int64, buffer=cnt.buf)   # 쓴, 끝, 준비 수, 렌더별(가져간, 렌더한, GPU)
    sapien, scene, moving, cams, used_mib = build_render([k for k in range(NCAM) if k % nrend == r])
    o = 3 + 3 * r; C[2] += 1
    while not C[1]:
        if C[0] > C[o]:
            k = int(C[0]); Q = P.copy(); C[o] = k
            render(sapien, scene, moving, cams, Q); C[o + 1] = k
        else:
            time.sleep(0)
    C[o + 2] = used_mib()[0]
    shm.close(); cnt.close()


def multi(nrend):
    """물리 1 + 렌더 nrend개 프로세스(카메라를 나눠 가짐)."""
    import multiprocessing as mp
    from multiprocessing import shared_memory
    w, ids = build_jolt(); n = len(ids)
    shm = shared_memory.SharedMemory(create=True, size=n * 7 * 4); cnt = shared_memory.SharedMemory(create=True, size=(3 + 3 * nrend) * 8)
    P = np.ndarray((n, 7), np.float32, buffer=shm.buf); C = np.ndarray((3 + 3 * nrend,), np.int64, buffer=cnt.buf); C[:] = 0; C[0] = -1
    for r in range(nrend): C[3 + 3 * r] = -1; C[4 + 3 * r] = -1
    ctx = mp.get_context('spawn'); prs = [ctx.Process(target=render_proc_multi, args=(shm.name, cnt.name, n, r, nrend)) for r in range(nrend)]
    for p in prs: p.start()
    while C[2] < nrend: time.sleep(0.01)
    for _ in range(int(1.0 / DT)): w.step()
    nst = int(SIM / DT); last = -1; waits = 0.0; t_phys = 0.0
    taken = lambda: min(int(C[3 + 3 * r]) for r in range(nrend)); rendered = lambda: min(int(C[4 + 3 * r]) for r in range(nrend))
    t0 = time.perf_counter()
    for i in range(nst):
        a = time.perf_counter(); w.step(); t_phys += time.perf_counter() - a
        f = int((i + 1) * DT * FPS)
        if f != last:
            last = f; a = time.perf_counter()
            while taken() < C[0]: time.sleep(0)
            waits += time.perf_counter() - a
            P[:] = w.poses(ids); C[0] = f
    while rendered() < C[0]: time.sleep(0)
    wall = time.perf_counter() - t0
    C[1] = 1
    for p in prs: p.join(60)
    gpu = int(sum(C[5 + 3 * r] for r in range(nrend)))
    shm.close(); shm.unlink(); cnt.close(); cnt.unlink()
    return dict(mode=f'multi{nrend}', read=READ, threads=TH, sim_s=SIM, frames=last + 1, renders_x_cams=(last + 1) * NCAM, rtf=SIM / wall, ms_physics_per_sim_s=t_phys / SIM * 1e3,
                ms_wait_for_render_per_sim_s=waits / SIM * 1e3, gpu_render_procs_mib=gpu, ok=bool(SIM / wall >= 4 and gpu <= 6144))


if __name__ == '__main__':
    row = one() if MODE == 'one' else (two() if MODE == 'two' else multi(int(MODE[5:])))
    print(json.dumps(row))
    row['merged_sleepers'] = bool(os.environ.get('K2_MERGE_SLEEPERS'))
    out = os.path.join(STAGE2, 'results', 'jolt', f'k2_{MODE}_{READ}_{TH}' + ('_merged' if row['merged_sleepers'] else '') + '.json')
    json.dump(dict(meta=dict(engine='jolt (jolt_mini, tight_nocache) + sapien 3.0.3 render-only'), rows=[row]), open(out, 'w'), indent=1)
