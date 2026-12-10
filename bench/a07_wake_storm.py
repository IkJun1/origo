"""12절 7 확인: 잠든 물체를 묶은 16 m 타일 n개가 한 프레임에 바뀔 때(깨우기 폭풍) 그 프레임의 렌더 시간. 10.2절은 타일 하나에 +3.7 ms였다.
P03 장면을 앉힌 뒤 렌더 전용 장면(렌더 프로세스와 같은 코드)에서 프레임 = 갱신 + 카메라 8대(128²) + CPU 읽기를 잰다.
실행: ~/micromamba/envs/ws-a/bin/python bench/a07_wake_storm.py  (결과 bench/out/a07_wake_storm.json)"""
import json, os, sys, time
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(os.path.dirname(HERE), 'src'), HERE]


def main():
    import p03_scene, sapien
    from origo.w_world.runner import package, slot, MAX_SLOTS
    from origo.o_optics.scene import RenderScene
    w, info = p03_scene.build(threads=8)
    pkg = package(w); ids = np.array(w.core.ids(), np.uint32)
    P = np.zeros((MAX_SLOTS, 7), np.float32); R = np.zeros(MAX_SLOTS, np.uint32); A = np.zeros(MAX_SLOTS, np.uint8)
    p_ = np.empty((len(ids), 7), np.float32); r_ = np.empty(len(ids), np.uint32); a_ = np.empty(len(ids), np.uint8); w.core.poses_into(ids, p_, r_, a_)
    sl = slot(ids); P[sl] = p_; R[sl] = r_; A[sl] = a_
    rs = RenderScene(pkg, MAX_SLOTS); rs.update(P, R, A, True)
    cams = [rs.scene.add_camera(f'e{k}', 128, 128, 1.2, 0.05, 200.0) for k in range(8)]
    for k, c in enumerate(cams): c.set_local_pose(sapien.Pose(P[pkg['torso_slots'][k], :3] + [0, 0, 0.65], P[pkg['torso_slots'][k], 3:7]))
    split = []
    def frame(merge=False):
        t = time.perf_counter(); n = rs.update(P, R, A, merge); t_up = time.perf_counter(); rs.scene.update_render(); split.append((t_up - t, time.perf_counter() - t_up))
        for c in cams: c.take_picture()
        for c in cams: c.get_picture('Color')
        return time.perf_counter() - t, n
    base = np.median([frame()[0] for _ in range(60)]) * 1e3
    tiles = sorted(rs.tiles, key=lambda k: -len(rs.tiles[k][0])); rows = [dict(tiles_changed=0, ms_frame=base, ms_next=base)]
    for n in (1, 4, 16, 64):
        f1, f2 = [], []
        for rep in range(5):
            pick = [min(rs.tiles[k][0]) for k in tiles[rep: rep + n] if rs.tiles[k][0]]
            A[pick] = 1; t1, nd = frame(); f1.append(t1); f2.append(frame()[0])      # 깨어남: 그 프레임에 타일에서 빼고 다시 만든다
            A[pick] = 0; frame(merge=True)                                              # 다시 잠듦: 편입(재지 않음)
        rows.append(dict(tiles_changed=nd, ms_frame=float(np.median(f1)) * 1e3, ms_next=float(np.median(f2)) * 1e3,
                         ms_update_python=float(np.median([split[-3 - 3 * i][0] for i in range(5)])) * 1e3))
        print(json.dumps(rows[-1]))
    rows[0]['n_tiles'] = len(rs.tiles)
    os.makedirs(os.path.join(HERE, 'out'), exist_ok=True)
    json.dump(rows, open(os.path.join(HERE, 'out', 'a07_wake_storm.json'), 'w'), indent=1); print(json.dumps(rows[0]))


if __name__ == '__main__':
    main()
