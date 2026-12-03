"""실험 장면을 관찰자(I03)로 본다: 스크립트 제어기의 B 명령을 Runner의 driver로 넣고 실시간으로 진행한다.
실행: ~/micromamba/envs/ws-a/bin/python bench/exp_view.py 01|02|03|04|05|07|09|10|11|12 [--offscreen] [--web [HOST:]PORT] [--sim 120] [--speed 1] [--noise-seed N] [--hold-k 5]
--noise-seed: 실행 잡음 시드(세계는 그대로). --hold-k: 몸통 선 자리 지키기 이득(0 끔, A112).
--web: 창 없이 그려 브라우저로 본다(기본 127.0.0.1, 예: --web 8000 → http://127.0.0.1:8000/).
키(관찰자 창): space 정지/재생, n·b 빠르게·느리게, c 개체 시점, v 자유 시점, k 저장, l 복원."""
import argparse, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'src'))
from wsim.w_world.runner import Runner


def scene(name, noise_seed=None, hold_k=None):
    if name in ('01', '02', '03', '04', '05', '07', '10', '11', '12'):          # 장면 + 스크립트 제어기가 있는 실험(EXP06은 빨리감기가 끼어 여기서 못 본다)
        import importlib
        E = importlib.import_module(f'wsim.experiments.exp{name}'); sc = E.build(); sc['puppet'].noise_seed = noise_seed
        if hold_k is not None: sc['world'].core.set_params({'hold_k': hold_k})
        return sc, E.script(sc, {}), [sc['puppet']]
    if name == '09':                                         # 두 개체: 개체 0이 0.5초마다 짧게 말한다
        from wsim.w_world.world import World
        from wsim.i_interface.puppet import Puppet
        w = World(seed=0, threads=4, air=dict(half=8.0, height=6.0)); w.add_agent(0, 0, 0); w.add_agent(3.0, 0, np.pi)
        w.add_object('granite', 'box', [0.05, 1.0, 1.0], [1.5, 1.5, 1.0], static=True)
        pa, pb = Puppet(w, 0), Puppet(w, 1)
        def talk():
            i = 0
            while True:
                t = np.arange(160) / 16000 + i * 0.01
                pa.voice = (0.7 * np.sin(2 * np.pi * 300 * t) * ((i % 50) < 20)).astype(np.float32); i += 1; yield
        return dict(world=w), talk(), [pa, pb]
    raise SystemExit(f'unknown experiment {name}')


def side_view(w, k=0):
    """첫 시점: 개체 k의 오른손을 오른쪽 앞에서 비스듬히 내려다본다(등 뒤에서 보면 몸통이 손과 작업대를 가린다)."""
    X = w.core.poses64(np.array([w.agents[k]['torso'], w.agents[k]['hand'][1]], np.uint32)); q = X[0, 3:7]
    yaw = np.arctan2(2 * (q[0] * q[3] + q[1] * q[2]), 1 - 2 * (q[2] ** 2 + q[3] ** 2))
    f = np.array([np.cos(yaw), np.sin(yaw), 0.0]); l = np.array([-np.sin(yaw), np.cos(yaw), 0.0])
    tgt = X[1, :3] + 0.2 * f + [0, 0, 0.1]; cam = tgt + 0.2 * f - 1.7 * l + [0, 0, 1.2]; d = tgt - cam          # 손 앞(작업대 윗면)을 35° 남짓 내려다본다
    return [*cam, float(np.arctan2(d[1], d[0])), float(np.arctan2(-d[2], np.hypot(d[0], d[1])))]


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('exp'); ap.add_argument('--offscreen', action='store_true')
    ap.add_argument('--web', default=None, help='[HOST:]PORT')
    ap.add_argument('--sim', type=float, default=120.0); ap.add_argument('--speed', type=float, default=1.0)
    ap.add_argument('--noise-seed', type=int, default=None); ap.add_argument('--hold-k', type=float, default=None)
    a = ap.parse_args()
    sc, gen, puppets = scene(a.exp, a.noise_seed, a.hold_k)
    obs = dict(mode='offscreen' if a.offscreen or a.web else 'window')
    if a.web:
        host, _, port = a.web.rpartition(':'); obs['stream'] = (host or '127.0.0.1', int(port))
    obs['cam0'] = side_view(sc['world'])
    r = Runner(sc['world'], render=True, sound=True, b_procs=False, fake=None, observer=obs)
    done = [False]
    def driver():
        if not done[0]:
            try: next(gen)
            except StopIteration: done[0] = True
        return np.stack([p.apply() for p in puppets])
    r.driver = driver; r.speed = a.speed
    try: r.run(a.sim, realtime=True)
    finally: r.close()
    print('ok', r.w.clock.time)
