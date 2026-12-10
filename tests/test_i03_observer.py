"""I03: 관찰자(별도 프로세스) — 정지·재생·배속·저장·복원·찌르기. 찌르기는 상한 있는 충격량이고 기록돼 재생하면 같은 결과(A 등급).
창 모드는 Xvfb에서 SAPIEN 뷰어로 돌려 캐릭터 시점 화면을 저장한다(사람이 볼 수 있게 bench/out/observer_*.png)."""
import os, shutil, subprocess, sys, time
import numpy as np
import pytest
from conftest import run, ROOT
from origo.w_world.world import World
from origo.w_world.runner import Runner
from origo.i_interface.observer import POKE_N_S


def test_observer_pause_speed_poke_save():
    from conftest import small_world
    w = small_world.__wrapped__()
    r = Runner(w, render=False, sound=False, b_procs=False, fake=None,
               observer=dict(mode='offscreen', fps=30.0, script=[(3, 'space'), (40, 'space'), (45, 'n'), (50, 'g'), (55, 'k')]))
    try:
        t = time.perf_counter(); r.run(2.0, realtime=True); wall = time.perf_counter() - t
        assert wall > 2.0                                             # 실시간 진행 + 정지 구간
        assert r.speed == 2.0 and r.saved is not None
        assert len(w.inputs) == 1 and np.linalg.norm(w.inputs[0][2]) <= POKE_N_S * (1 + 1e-6)
    finally:
        r.close()


def test_poke_log_replays_bitwise(small_world):
    w = small_world; run(w, 10); s0 = w.save()
    b = w.agents[0]['hand'][1]; w.poke(b, [1.0, 0, 0.5], [0, 0, 1.0]); run(w, 60, 0.1)
    w2 = World.restore(s0, threads=4); w2.pending = list(w.inputs); run(w2, 60, 0.1)
    assert w2.state_hash() == w.state_hash()


def test_observer_restore_goes_back():
    from conftest import small_world
    w = small_world.__wrapped__()
    r = Runner(w, render=False, sound=False, b_procs=False, fake=None, observer=dict(mode='offscreen', fps=60.0, script=[(2, 'k'), (40, 'l')]))
    try:
        r.run(1.0, realtime=True)
        assert r.w is not w and r.w.clock.tick < 100 * 5                   # 저장한 틱으로 돌아갔다
    finally:
        r.close()


@pytest.mark.skipif(shutil.which('xvfb-run') is None, reason='Xvfb 없음')
def test_observer_window_character_view():
    out = os.path.join(ROOT, 'bench', 'out'); os.makedirs(out, exist_ok=True)
    for name in ('observer_free.png', 'observer_char.png'):                 # 앞 실행의 화면이 남아 있으면 관찰자가 죽어도 통과했다
        if os.path.exists(os.path.join(out, name)): os.remove(os.path.join(out, name))
    r = subprocess.run(['xvfb-run', '-a', sys.executable, os.path.join(ROOT, 'tests', 'observer_window.py'), out], capture_output=True, text=True, timeout=600)
    assert 'ok' in r.stdout, r.stdout[-2000:] + r.stderr[-3000:]
    from PIL import Image
    for name in ('observer_free.png', 'observer_char.png'):
        img = np.asarray(Image.open(os.path.join(out, name)))
        assert img.std() > 3, name                                          # 무언가 그렸다


def test_observer_runs_experiment_scene():
    """실험 장면(EXP09)을 관찰자(화면 밖)로 실시간 진행한다: 스크립트 제어기가 Runner의 driver로 B 명령을 낸다."""
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'exp_view.py'), '09', '--offscreen', '--sim', '1.0', '--speed', '2'], capture_output=True, text=True, timeout=600)
    assert r.stdout.strip().splitlines()[-1].startswith('ok'), r.stdout[-1000:] + r.stderr[-2000:]


def test_observer_browser_stream():
    """브라우저 보기(--web): 관찰자가 화면 밖으로 그린 프레임이 /stream에 JPEG로 나오고, /key 입력이 자유 시점을 옮긴다."""
    import socket, urllib.request
    from origo.i_interface.observer import fly, fly_quat
    assert np.allclose(fly_quat(0.0, 0.35), [np.cos(0.175), 0, np.sin(0.175), 0])          # 처음 창 없는 카메라와 같은 자세
    s = fly([0, 0, 1, 0, 0], 'w'); assert np.allclose(s[:3], [0.25, 0, 1])
    with socket.socket() as so: so.bind(('127.0.0.1', 0)); port = so.getsockname()[1]
    p = subprocess.Popen([sys.executable, os.path.join(ROOT, 'tools', 'exp_view.py'), '09', '--web', str(port), '--sim', '6.0'], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for _ in range(600):
            try: urllib.request.urlopen(f'http://127.0.0.1:{port}/', timeout=1).read(); break
            except OSError: time.sleep(0.1)
        assert urllib.request.urlopen(f'http://127.0.0.1:{port}/key?k=w', timeout=2).status == 204
        data = urllib.request.urlopen(f'http://127.0.0.1:{port}/stream', timeout=5).read(200000)
        assert data.count(b'\xff\xd8') >= 2                                              # JPEG 둘 이상
    finally:
        p.kill(); p.wait()
