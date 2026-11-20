"""질문 14 보충(Jolt 조합): 물리 엔진 밖(Jolt)의 자세를 SAPIEN 렌더 전용 장면에 넣는 비용. q14_render.py와 같은 시각 장면에서
렌더 묶음(카메라 8대)마다 움직이는 물체 273개(깨어 있는 200 + 개체 몸 73)의 자세를 Python으로 set_pose한 뒤 update_render + take_picture."""
import sys, os
src = open(os.path.join(os.path.dirname(__file__), 'q14_render.py')).read().split('base = used_mib()')[0]
exec(src)
ents = [e for e in scene.entities if e.find_component_by_type(sapien.render.RenderBodyComponent) is not None]
moving = ents[1 + 5000: 1 + 5000 + 200 + 8 * 7][:273]
rng = np.random.default_rng(0)
poses = [sapien.Pose(rng.normal(size=3) * 0.01 + np.array(e.pose.p), [1, 0, 0, 0]) for e in moving]
rows = []
for res in [128, 256]:
    cams = []
    for k, (ax, ay) in enumerate(AGENTS):
        c = scene.add_camera(f'x{res}_{k}', res, res, 1.2, 0.05, 100.0); yaw = np.arctan2(ay, ax)
        c.set_local_pose(sapien.Pose([ax, ay, 1.6], [np.cos(yaw / 2), 0, 0, np.sin(yaw / 2)])); cams.append(c)
    for mode in ['cpu', 'cuda']:
        n = 0; t_pose = 0.0; t0 = time.perf_counter()
        while time.perf_counter() - t0 < 5.0:
            a = time.perf_counter()
            for e, p in zip(moving, poses): e.set_pose(p)
            t_pose += time.perf_counter() - a
            scene.update_render()
            for c in cams: c.take_picture()
            for c in cams: img = c.get_picture('Color') if mode == 'cpu' else c.get_picture_cuda('Color')
            n += len(cams)
        wall = time.perf_counter() - t0
        rows.append(dict(res=res, readback=mode, fps=n / wall, ms_set_pose_273_per_batch=t_pose / (n / 8) * 1e3, ok=bool(n / wall >= 960)))
    for c in cams: scene.remove_camera(c)
save('q14_render_external_poses', rows, note='poses pushed from Python per 8-camera batch')
