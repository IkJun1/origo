"""놀이터: 세계 보기에서 놓기·조종(A121). 기준은 돌리기 전에 적었다:
- 화면 시선이 땅과 만나는 점: 그 점의 높이는 땅 높이와 1 mm 안이고 시선 위에 있다(1 mm 안). 하늘을 보는 시선은 None.
- 자연 세계(시드 0) 야영지에 사람·토끼·사슴·돌·바위·부싯돌·막대·나무·어린 나무를 하나씩 놓는다: 개체·동물·물체·뿌리 수가 하나씩 는다.
  3초 뒤 놓은 물체(동물 빼고)는 놓은 자리에서 수평 0.5 m 안이고 땅 높이 − 5 cm보다 위다(튀거나 땅에 빠지지 않는다). 나무 줄기는 서 있다(수평 이동 1 cm 안).
  상세 창 밖, 사람 수 상한을 넘으면 ValueError. 장부가 닫힌다.
- 조종: +x를 보는 개체에 앞으로 걷기 3초 → +x로 2.5~4.5 m(걷기 1.4 m/s), 옆으로 0.3 m 안. 카메라 yaw를 +90°로 돌리고 2초 걸으면 몸통 yaw가 그 0.15 rad 안.
  Shift(달리기)로 2초 → 마지막 1초 평균 속력 > 2 m/s.
- 집기: 개체 앞 1 m 돌에 e → 20초 안에 오른손이 그 돌을 쥐고, 돌 바닥이 땅보다 0.4 m 넘게 위다(들고 섰다). 2 m 걸어도 쥐고 있다. 다시 e → 놓고 3초 안에 땅에 닿는다(바닥이 땅 + 5 cm 안).
- 고개(A125 키 [ ], 고개 좌우 스위치를 켠 세계, A144): 조종 중 [ 한 번 → 고개 좌우 각 +0.43 rad(1.3/3) 0.01 안, 네 번 → +1.3(상한), ] 여섯 번 → −1.3. 서 있는 몸통 yaw는 0.01 rad 안 그대로.
- 브라우저 길(tools/world_view.py --web): /cmd place(사람) → 상태의 개체 1, '놓았습니다' 알림. /cmd play → 상태 player 0, 시점 play."""
import os, socket, subprocess, sys, time, json
import urllib.request
import numpy as np
import pytest
from conftest import ROOT
from origo.w_world.world import World
from origo.i_interface.sandbox import Sandbox, ground_hit, KINDS
from origo.i_interface import body_spec as bs


@pytest.fixture(scope='module')
def nat():
    return World(seed=0, threads=4, nature=True)


def ticks(w, sb, s, every=None):
    for i in range(int(round(s / 0.01))):
        w.control_tick(sb.rows())
        if every: every(i)


def yaw_of(w, k):
    q = w.core.poses64(np.array([w.agents[k]['torso']], np.uint32))[0, 3:7]
    return float(np.arctan2(2 * (q[0] * q[3] + q[1] * q[2]), 1 - 2 * (q[2] ** 2 + q[3] ** 2)))


def torso_x(w, k): return w.core.poses64(np.array([w.agents[k]['torso']], np.uint32))[0, :3]


def test_ground_hit(nat):
    o = np.array([0.0, -25.0, nat.ground(0, -25) + 6.0]); d = np.array([0.0, 1.0, -0.2]); d /= np.linalg.norm(d)
    p = ground_hit(nat, o, d)
    assert p is not None and abs(p[2] - nat.ground(p[0], p[1])) < 1e-3
    assert np.linalg.norm(np.cross(p - o, d)) < 1e-3
    assert ground_hit(nat, o, [0.0, 0.0, 1.0]) is None


def test_place_every_kind_stays_put():
    w = World(seed=0, threads=4, nature=True); notes = []; sb = Sandbox(w, 2, notes)
    n_ag, n_an, n_ob, n_rt = len(w.agents), len(w.animals.a), len(w.objects), len(w.nature.roots)
    spots = dict(person=(-8.0, 4.0), hare=(6.0, -12.0), deer=(10.0, -12.0), stone=(-4.0, 4.0), boulder=(0.0, 4.0), flint=(4.0, 4.0), stick=(8.0, 4.0),
                 tree=(6.0, -6.0), sapling=(9.0, -6.0))       # 동물은 사람에게서 달아난다(사슴 25 m): 물체 줄과 떨어진 곳, 달아나는 쪽도 물체 밖
    made = {k: sb.place(k, *spots[k]) for k in KINDS}
    assert len(w.agents) == n_ag + 1 and len(w.animals.a) == n_an + 2 and len(w.nature.roots) == n_rt + 2
    assert len(w.objects) > n_ob + 6
    with pytest.raises(ValueError): sb.place('stone', 500.0, 0.0)
    sb.place('person', 3.0, -3.0)
    with pytest.raises(ValueError): sb.place('person', 3.0, -5.0)
    x0 = {k: w.body_frame(o)[1].copy() for k, o in made.items() if k not in ('person', 'hare', 'deer')}
    ticks(w, sb, 3.0)
    for k, x in x0.items():
        x1 = w.body_frame(made[k])[1]; lo = w.mesh_world(made[k])[0][:, 2].min()
        assert np.hypot(*(x1[:2] - x[:2])) < (0.01 if k in ('tree', 'sapling') else 0.5), (k, x, x1)
        assert lo > w.ground(*x1[:2]) - 0.05, (k, lo)
    assert all(w.animals.a[made[k]]['alive'] for k in ('hare', 'deer'))
    w.ledger.check_closed()


def test_play_walk_turn_run_and_grab():
    w = World(seed=0, threads=4, nature=True); notes = []; sb = Sandbox(w, 2, notes)
    k = sb.place('person', 0.0, 3.0, 0.0); ticks(w, sb, 0.5)
    assert sb.command(('play', k)) and sb.player == k
    x0 = torso_x(w, k); sb.command(('drive', 1.0, 0.0, 0.0, False)); ticks(w, sb, 3.0); d = torso_x(w, k) - x0
    assert 2.5 < d[0] < 4.5 and abs(d[1]) < 0.3, d
    sb.command(('drive', 1.0, 0.0, np.pi / 2, False)); ticks(w, sb, 2.0)
    assert abs(yaw_of(w, k) - np.pi / 2) < 0.15, yaw_of(w, k)
    sb.command(('drive', 1.0, 0.0, np.pi / 2, True)); ticks(w, sb, 1.0); x1 = torso_x(w, k); ticks(w, sb, 1.0)
    assert np.hypot(*(torso_x(w, k) - x1)[:2]) > 2.0
    sb.command(('drive', 0.0, 0.0, np.pi / 2, False)); ticks(w, sb, 1.0)
    c = torso_x(w, k); st = sb.place('stone', c[0], c[1] + 1.0); ticks(w, sb, 1.0)
    sb.command(('act', 'grab'))
    for _ in range(20):
        ticks(w, sb, 1.0)
        if sb.task is None: break
    hb = w.core.gripped(k, 1); x = w.body_frame(st)[1]; lo = w.mesh_world(st)[0][:, 2].min()
    assert hb == w.objects[st]['body'] and lo > w.ground(*x[:2]) + 0.4, (hb, lo - w.ground(*x[:2]), notes)
    sb.command(('drive', 1.0, 0.0, np.pi / 2, False)); ticks(w, sb, 1.5); sb.command(('drive', 0.0, 0.0, np.pi / 2, False)); ticks(w, sb, 0.5)
    assert w.core.gripped(k, 1) == w.objects[st]['body']
    sb.command(('act', 'grab')); ticks(w, sb, 3.0)
    x = w.body_frame(st)[1]; lo = w.mesh_world(st)[0][:, 2].min()
    assert w.core.gripped(k, 1) < 0 and lo < w.ground(*x[:2]) + 0.05, lo - w.ground(*x[:2])
    w.ledger.check_closed()


def test_play_turn_head():
    w = World(seed=0, threads=4, nature=True, head_turn=True); sb = Sandbox(w, 2, [])
    k = sb.place('person', 0.0, 3.0, 0.0); ticks(w, sb, 0.5); sb.command(('play', k)); y0 = yaw_of(w, k)
    sb.command(('head', 'left')); ticks(w, sb, 0.1); assert abs(w.gaze_yaw[k] - 1.3 / 3) < 0.01
    for _ in range(3): sb.command(('head', 'left'))
    ticks(w, sb, 0.1); assert abs(w.gaze_yaw[k] - 1.3) < 1e-6
    for _ in range(6): sb.command(('head', 'right'))
    ticks(w, sb, 0.5); assert abs(w.gaze_yaw[k] + 1.3) < 1e-6 and abs(yaw_of(w, k) - y0) < 0.01


def test_world_view_browser_place_and_play():
    with socket.socket() as so: so.bind(('127.0.0.1', 0)); port = so.getsockname()[1]
    p = subprocess.Popen([sys.executable, os.path.join(ROOT, 'tools', 'world_view.py'), '--web', str(port), '--sim', '120'], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    get = lambda path: urllib.request.urlopen(f'http://127.0.0.1:{port}{path}', timeout=3).read()
    try:
        for _ in range(1200):
            try: get('/state'); break
            except OSError: time.sleep(0.1)
        def wait_for(f, s=20.0):
            t = time.time()
            while time.time() - t < s:
                S = json.loads(get('/state'))
                if f(S): return S
                time.sleep(0.2)
            raise AssertionError(S)
        S = json.loads(get('/state')); assert [t[0] for t in S['tools']] == list(KINDS)
        get('/cmd?c=place&k=person&u=0.5&v=0.6')
        S = wait_for(lambda S: len(S['status'].get('agents', [])) == 1)
        assert any('놓았습니다' in t for _, t in S['events']), S['events']
        get('/cmd?c=play')
        wait_for(lambda S: S['status'].get('player') == 0 and S['view'] == 'play')
    finally:
        p.kill(); p.wait()
