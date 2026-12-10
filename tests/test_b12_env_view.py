"""Env에 웹뷰 붙이기(C가 조종하는 사람을 브라우저로 본다). 기준은 돌리기 전에 적었다:
- 같은 시드·같은 행동 열(걷기·돌기·손·고개 좌우, 120스텝)이면 화면을 켠 Env와 끈 Env의 관측이 스텝마다 비트 같다(시각 제외: 다른 Env 시험과 같다).
  두 쪽 다 마지막 눈 영상이 0이 아니다(렌더가 돈다).
- 브라우저 길: /state의 상태에 개체 1명, env.show로 보낸 값이 패널(rec)에 그대로 있고 패널 제목은 'C'. /frame은 JPEG(FF D8로 시작).
- 관찰자는 세계를 바꾸지 못한다: /cmd 저장 → '보기만' 알림.
- 정지: /cmd pause 뒤 env.step 10번이 1초 안에 다 돌아오지 않는다(세계가 멈추면 C도 기다린다. 물리는 지연 40 ms만큼(4스텝) 앞서 있을 수 있어
  처음 몇 번은 돌아올 수 있다). 다시 pause → 10초 안에 10번 다 돌아온다."""
import json, socket, threading, time
import urllib.request
import numpy as np
from origo.b_body.env import Env
from origo.b_body import contract_c as CC

FIELDS = [f for f in CC.OBS.names if f != 'vision']


def act(t):
    a = CC.still(1); a['torso'][:, 0] = 0.8; a['torso'][:, 2] = 0.4 * np.sin(t / 20)
    a['hand_x'][:] = [[0.3, 0.25, 0.1 * np.sin(t / 9)], [0.3, -0.25, 0.0]]; a['stiff'][:] = 1.0; a['gaze_yaw'] = 0.8 * np.sin(t / 15)
    return a


def run(view):
    env = Env(seed=4, n_agents=1, render=True, sound=False, view=view)
    try:
        obs = [env.reset()]
        for t in range(120): obs.append(env.step(act(t)))
        return env, obs
    except BaseException:
        env.close(); raise


def test_env_view_same_obs_browser_and_pause():
    with socket.socket() as so: so.bind(('127.0.0.1', 0)); port = so.getsockname()[1]
    env0, obs0 = run(None); env0.close()
    env, obs = run(port)
    get = lambda path: urllib.request.urlopen(f'http://127.0.0.1:{port}{path}', timeout=5).read()
    try:
        for t, (a, b) in enumerate(zip(obs0, obs)):
            assert all(np.array_equal(a[f], b[f]) for f in FIELDS), t
        assert obs0[-1]['vision'].any() and obs[-1]['vision'].any()
        env.show({'에피소드': 3, '배고픔': 0.25, '하는 일': '걷기'})
        def wait_for(f, s=20.0):
            t0 = time.time()
            while time.time() - t0 < s:
                env.step(act(0)); S = json.loads(get('/state'))
                if f(S): return S
                time.sleep(0.05)
            raise AssertionError(S)
        S = wait_for(lambda S: S['status'].get('rec'))
        assert len(S['status']['agents']) == 1 and S['status']['rec'] == {'에피소드': 3, '배고픔': 0.25, '하는 일': '걷기'} and S['status']['rec_title'] == 'C'
        assert get('/frame?n=0')[:2] == b'\xff\xd8'
        get('/cmd?c=save'); wait_for(lambda S: any('보기만' in e for _, e in S['events']))
        get('/cmd?c=pause'); wait_for(lambda S: S['paused'])
        done = []; th = threading.Thread(target=lambda: [done.append(env.step(act(0))) for _ in range(10)], daemon=True); th.start(); th.join(1.0)
        assert len(done) < 10, len(done)
        get('/cmd?c=pause'); th.join(10.0); assert len(done) == 10
    finally:
        env.close()
