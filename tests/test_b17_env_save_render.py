"""렌더를 켠 Env 저장(사용자 보고: 병렬에서 save가 A를 죽임). 기준은 돌리기 전에 적었다:
- 묶음 20~36의 매 스텝에서 save가 성공한다(묶음 5틱 × 프레임 16틱: 저장 시점의 프레임 위상 16가지를 모두 지난다. 고치기 전에는 묶음 28 = 위상 12에서
  B가 이미 읽은 묶음의 프레임까지 담으려다 'image is gone'으로 A가 죽었다).
- 묶음 28에서 저장한 것을 복원한 뒤 같은 10스텝의 관측이 원래와 비트 같다(시각 포함).
- A 프로세스가 죽으면 save()는 5초 안에 RuntimeError('A process died')를 내고 close()는 오류 없이 정리한다(전에는 EOFError, BrokenPipeError).
- 관찰자 자식이 뜨자마자 죽으면 Runner()가 30초 안에 RuntimeError를 낸다(전에는 준비 신호를 300초 기다렸고, 큰 장면이면 부모가 쥔 자식 쪽 파이프 끝 때문에 장면 보내기에서 영원히 막혔다)."""
import time
import numpy as np
import pytest
from origo.b_body.env import Env
from origo.b_body import contract_c as CC


def act(t):
    a = CC.still(1); a['torso'][0] = [0.5 + 0.3 * np.sin(t / 5), 0.0, 0.4 * np.cos(t / 4)]; a['gaze'] = 0.2 * np.sin(t / 3); return a


def test_save_every_frame_phase_with_render():
    env = Env(seed=1, n_agents=1, render=True, sound=False, threads=1)
    try:
        env.reset(); blobs = {}; obs = {}
        for t in range(40):
            if 20 <= t <= 36: blobs[t] = env.save()
            obs[t + 1] = env.step(act(t))
        env.restore(blobs[28])
        for t in range(28, 38):
            o = env.step(act(t)); assert all(np.array_equal(o[f], obs[t + 1][f]) for f in CC.OBS.names), t
    finally:
        env.close()


def test_dead_a_process_errors():
    env = Env(seed=0, n_agents=1, render=False, sound=False, threads=1)
    env.reset(); env.step(CC.still(1)); env.proc.kill(); env.proc.join(10); t = time.perf_counter()
    with pytest.raises(RuntimeError, match='A process died'): env.save()
    assert time.perf_counter() - t < 5
    env.close(); assert env.proc is None


def test_child_dying_at_start_fails_fast():
    from origo.w_world.world import World
    from origo.w_world.runner import Runner
    w = World(seed=0, threads=1); w.add_agent(0.0, 0.0, 0.0); t = time.perf_counter()
    with pytest.raises(RuntimeError, match='child process died'):
        Runner(w, render=False, sound=False, b_procs=False, fake=None, observer=dict(mode='offscreen', no_such_option=1))   # 관찰자 main이 TypeError로 죽는다
    assert time.perf_counter() - t < 30
