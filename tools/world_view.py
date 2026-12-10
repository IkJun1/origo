"""실험 없이 시드 하나로 세계를 띄워 자유 시점으로 돌아다니며 본다(A96 자연 채우기, A97 창이 시점을 따라감).
실행: ~/micromamba/envs/ws-a/bin/python tools/world_view.py [--seed 0] [--web [HOST:]PORT] [--sim 3600] [--speed 1] [--cam X Y Z YAW PITCH]
--web: 창 없이 그려 브라우저로 본다(예: --web 8000 → http://127.0.0.1:8000/, 지도는 /map). 개체가 없으면 상세 창(128 m)이 자유 시점의 청크로 옮겨 간다.
브라우저 화면 왼쪽 위 '놓기'로 사람·동물·돌·나무를 땅에 놓고, '내 캐릭터'로 개체 하나를 조종한다(놀이터, A121). 개체를 놓으면 상세 창은 그 자리에 머문다."""
import argparse, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'src'))
from origo.w_world.world import World
from origo.w_world.runner import Runner
from origo.i_interface.sandbox import Sandbox, KINDS

AGENTS = 8           # 놓을 수 있는 사람 수(버스 개체 칸)

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--seed', type=int, default=0); ap.add_argument('--web', default=None, help='[HOST:]PORT')
    ap.add_argument('--offscreen', action='store_true'); ap.add_argument('--sim', type=float, default=3600.0); ap.add_argument('--speed', type=float, default=1.0)
    ap.add_argument('--cam', type=float, nargs=5, default=None, metavar=('X', 'Y', 'Z', 'YAW', 'PITCH'), help='첫 자유 시점(세계 좌표 m, rad, pitch + = 아래). 그 청크에 상세 창을 연다')
    a = ap.parse_args()
    chunk = (0, 0) if a.cam is None else (int(np.floor((a.cam[0] + 64) / 128)), int(np.floor((a.cam[1] + 64) / 128)))
    w = World(seed=a.seed, threads=4, nature=True, detail_chunk=chunk)
    cam0 = [0.0, -25.0, w.ground(0.0, -25.0) + 6.0, np.pi / 2, 0.2] if a.cam is None else list(a.cam)
    obs = dict(mode='offscreen' if a.offscreen or a.web else 'window', cam0=cam0, title=f'자연 세계 · 시드 {a.seed}', tools=[[k, v] for k, v in KINDS.items()])
    if a.web:
        host, _, port = a.web.rpartition(':'); obs['stream'] = (host or '127.0.0.1', int(port))
    r = Runner(w, render=False, sound=False, b_procs=False, fake=None, observer=obs, agent_slots=AGENTS); r.speed = a.speed
    sb = Sandbox(w, AGENTS, r.notes)
    r.driver = sb.rows; r.on_command = sb.command; r.on_world = sb.set_world
    r.status_extra = lambda: dict(player=sb.player)
    try: r.run(a.sim, realtime=True)
    finally: r.close()
    print('ok', r.w.clock.time)
