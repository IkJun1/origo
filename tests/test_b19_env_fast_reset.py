"""프로세스 안 reset·restore(A147, C 사용자 요청 9번). 기준은 돌리기 전에 적었다(렌더·소리 켬, 사람 1명, 걷기·고개·발성을 바꾸는 행동 30스텝):
- 두 번째·세 번째 reset은 A 프로세스를 다시 띄우지 않고(pid 같음) 0.3초 안에 끝나며(새로 띄우면 약 1.3초), 그 뒤 같은 행동의 관측이 처음 reset 뒤 관측과 비트 같다(시각·청각 포함).
- 15스텝에서 저장, 25스텝에서 저장한 뒤 15로 되돌리면 16~25 관측이 같고, 거기서 25로 되돌리면(앞으로) 26~30 관측이 같다. pid 같음."""
import time
import numpy as np
from origo.b_body.env import Env
from origo.b_body import contract_c as CC


def act(t):
    a = CC.still(1); a['torso'][0] = [0.5 + 0.3 * np.sin(t / 5), 0.0, 0.4 * np.cos(t / 4)]; a['gaze'] = 0.2 * np.sin(t / 3)
    if 5 <= t < 20: a['voice'][0] = [130.0, 65.0, 1.0, 700.0, 1200.0, 2600.0, 4000.0]
    return a


def same(a, b): return all(np.array_equal(a[f], b[f]) for f in CC.OBS.names)


def test_reset_and_restore_in_process():
    env = Env(seed=2, n_agents=1, render=True, sound=True, threads=1)
    try:
        ref = [env.reset()]; pid = env.proc.pid; blobs = {}
        for t in range(30):
            if t in (15, 25): blobs[t] = env.save()
            ref.append(env.step(act(t)))
        for _ in range(2):
            t0 = time.perf_counter(); o = env.reset(); dt = time.perf_counter() - t0
            assert env.proc.pid == pid and dt < 0.3 and same(o, ref[0]), dt
            for t in range(30): assert same(env.step(act(t)), ref[t + 1]), t
        o = env.restore(blobs[15]); assert same(o, ref[15])
        for t in range(15, 25): assert same(env.step(act(t)), ref[t + 1]), t
        o = env.restore(blobs[25]); assert same(o, ref[25])
        for t in range(25, 30): assert same(env.step(act(t)), ref[t + 1]), t
        assert env.proc.pid == pid
    finally:
        env.close()
