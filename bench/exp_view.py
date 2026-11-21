"""실험 장면을 관찰자(I03)로 본다: 스크립트 제어기의 B 명령을 Runner의 driver로 넣고 실시간으로 진행한다.
실행: ~/micromamba/envs/ws-a/bin/python bench/exp_view.py 01|03|04|09 [--offscreen] [--sim 120] [--speed 1]
키(관찰자 창): space 정지/재생, n·b 빠르게·느리게, c 개체 시점, v 자유 시점, k 저장, l 복원."""
import argparse, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'src'))
from wsim.w_world.runner import Runner


def scene(name):
    if name == '01':
        from wsim.experiments import exp01 as E; sc = E.build(); return sc, E.script(sc, {}), [sc['puppet']]
    if name == '03':
        from wsim.experiments import exp03 as E; sc = E.build(); return sc, E.script(sc, {}), [sc['puppet']]
    if name == '04':
        from wsim.experiments import exp04 as E; sc = E.build(); return sc, E.script(sc, {}), [sc['puppet']]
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


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('exp'); ap.add_argument('--offscreen', action='store_true')
    ap.add_argument('--sim', type=float, default=120.0); ap.add_argument('--speed', type=float, default=1.0)
    a = ap.parse_args()
    sc, gen, puppets = scene(a.exp)
    r = Runner(sc['world'], render=True, sound=True, b_procs=False, fake=None, observer=dict(mode='offscreen' if a.offscreen else 'window'))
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
