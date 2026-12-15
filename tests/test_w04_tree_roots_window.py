"""창이 옮겨 가도 나무 뿌리 이음이 지운 지형 몸체를 가리키지 않는다(A157). 자연 세계에서 사람이 걸어 곁 창이 열리고 상세 창이 그리로 옮겨 가면
곁 창 지형 몸체를 지웠는데, 그 땅에 뿌리 이음(구속)으로 묶인 나무는 얼리지 않아 구속이 지운 몸체를 가리킨 채 남았다(Jolt 구속이 해제된 메모리를 읽어
나무 섬이 NaN이 되거나 세그폴트, 손을 아무렇게나 움직인 긴 실행에서 둘 다 났다). 기준은 돌리기 전에 적었다(따로 프로세스):
- 곁 창 (1, 0)을 열고 상세 창을 (1, 0)으로 옮긴 뒤, 그 청크의 나무마다 뿌리 이음이 살아 있다(코어 constraint_alive).
- 그 뒤 제어 틱 200개를 돌려도 프로세스가 죽지 않고, 모든 몸체 자세가 유한하며 코어 nan_rescues = 0, 그 청크 나무 줄기는 1° 넘게 기울지 않는다."""
import json
import os
import subprocess
import sys

SCRIPT = r'''
import json, numpy as np
from origo.w_world.world import World
w = World(seed=0, threads=2, nature=True)
w._add_side((1, 0))
w.move_detail((1, 0))
roots = {tr: rec for tr, rec in w.nature.roots.items() if w.objects[tr]['body'] is not None and w.in_window(w.core.poses64(np.array([w.objects[tr]['body']], np.uint32))[0])}
alive = [bool(rec['con'] is not None and w.core.constraint_alive(rec['con'])) for rec in roots.values() if rec['base_local'] is not None]
b = np.array([w.objects[tr]['body'] for tr in roots], np.uint32); q0 = w.core.poses64(b)[:, 3:7]
for _ in range(200): w.control_tick()
ids = np.array([r['body'] for r in w.objects.values() if r['body'] is not None], np.uint32); P = w.core.poses64(ids)
q1 = w.core.poses64(b)[:, 3:7]; tilt = np.degrees(2 * np.arccos(np.clip(np.abs((q0 * q1).sum(1)), 0, 1))).max()
print(json.dumps(dict(n=len(alive), alive=all(alive), finite=bool(np.isfinite(P).all()), nan=int(w.core.nan_rescues), tilt=float(tilt))))
'''


def test_tree_roots_follow_window_move():
    env = dict(os.environ, PYTHONPATH=os.path.join(os.path.dirname(__file__), '..', 'src'))
    r = subprocess.run([sys.executable, '-c', SCRIPT], capture_output=True, text=True, env=env, timeout=600)
    assert r.returncode == 0, (r.returncode, r.stderr[-2000:])
    o = json.loads(r.stdout.strip().splitlines()[-1])
    assert o['n'] > 0 and o['alive'] and o['finite'] and o['nan'] == 0 and o['tilt'] <= 1.0, o
