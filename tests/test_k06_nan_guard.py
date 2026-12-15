"""코어 NaN 지킴(A157). 자연 세계에서 손을 아무렇게나 움직이는 사람 4명을 수만 제어 틱 돌리면 한 스텝에 묶인 몸체 섬 하나(약 30개)의
자세가 NaN이 되고, 다음 땅 밑 지킴(`ground_guard` → `hf_height`)이 NaN 좌표로 높이장 배열 밖을 읽어 세그폴트로 죽었다(HEAD도 같다).
기준은 돌리기 전에 적었다(세그폴트도 실패로 세도록 따로 프로세스에서 돈다):
- 지형 위 상자에 NaN 속도를 주고 제어 틱 하나를 돌려도 프로세스가 죽지 않는다.
- 그 상자의 자세·속도가 모두 유한하고, 위치는 NaN을 주기 전 자리에서 1 mm 안이며, 코어 `nan_rescues`가 1이다(되돌린 뒤 잠재워 땅 접촉에서 다시 NaN이 나지 않는다).
- 2 m 떨어진 다른 상자는 영향을 받지 않는다(위치 1 mm 안)."""
import json
import os
import subprocess
import sys

SCRIPT = r'''
import json, numpy as np
from origo.w_world.world import World
w = World(seed=0, threads=2)
g = w.ground(0.0, 0.0); g2 = w.ground(2.0, 0.0)
a = w.add_object('granite', 'box', [0.1, 0.1, 0.1], [0.0, 0.0, g + 0.1]); b = w.add_object('granite', 'box', [0.1, 0.1, 0.1], [2.0, 0.0, g2 + 0.1])
for _ in range(50): w.control_tick()
ia, ib = w.objects[a]['body'], w.objects[b]['body']
P0 = w.core.poses64(np.array([ia, ib], np.uint32))
w.core.set_velocity(ia, np.array([np.nan, 0, 0], np.float32), np.zeros(3, np.float32))
w.control_tick()
P1 = w.core.poses64(np.array([ia, ib], np.uint32))
print(json.dumps(dict(finite=bool(np.isfinite(P1).all()), da=float(np.linalg.norm(P1[0, :3] - P0[0, :3])), db=float(np.linalg.norm(P1[1, :3] - P0[1, :3])), n=int(w.core.nan_rescues))))
'''


def test_nan_body_is_restored_not_crash():
    env = dict(os.environ, PYTHONPATH=os.path.join(os.path.dirname(__file__), '..', 'src'))
    r = subprocess.run([sys.executable, '-c', SCRIPT], capture_output=True, text=True, env=env, timeout=300)
    assert r.returncode == 0, (r.returncode, r.stderr[-2000:])
    o = json.loads(r.stdout.strip().splitlines()[-1])
    assert o['finite'] and o['da'] <= 1e-3 and o['db'] <= 1e-3 and o['n'] == 1, o
