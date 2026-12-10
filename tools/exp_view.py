"""실험 장면을 관찰자(I03)로 본다: 스크립트 제어기의 B 명령을 Runner의 driver로 넣고 실시간으로 진행한다.
실행: ~/micromamba/envs/ws-a/bin/python tools/exp_view.py [01|02|03|04|05|07|09|10|11|12] [--offscreen] [--web [HOST:]PORT] [--sim 3600] [--speed 1] [--noise-seed N] [--hold-k 5] [--size 1280x720]
--noise-seed: 실행 잡음 시드(세계는 그대로). --hold-k: 몸통 선 자리 지키기 이득(0 끔, A112).
--web: 창 없이 그려 브라우저로 본다(기본 127.0.0.1, 예: --web 8000 → http://127.0.0.1:8000/).
브라우저 화면에 단추·상태 줄·개체 패널(쥔 것)·실험 기록이 있고 ?로 조작법을 본다. 되돌리기(복원)를 하면 실험 스크립트는 멈추고, '처음부터'는 장면을 다시 만든다. 화면 위 목록에서 다른 실험으로 바꾼다(다시 실행하지 않는다)."""
import argparse, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'src'))
from origo.w_world.runner import Runner

EXPS = ('01', '02', '03', '04', '05', '07', '09', '10', '11', '12')


def title(name, noise_seed=None, hold_k=None):
    """화면 제목: 모듈 설명 첫머리(예: 'EXP07 수렵')와 바꾼 몸 조건."""
    t = f'EXP{name}'
    if name != '09':
        import importlib
        doc = (importlib.import_module(f'origo.experiments.exp{name}').__doc__ or '').strip(); t = doc.split('(')[0].split(':')[0].strip() or t
    else: t = 'EXP09 소리'
    extra = ([f'잡음 시드 {noise_seed}'] if noise_seed is not None else []) + ([f'몸통 선 자리 {"켬" if hold_k else "끔"}'] if hold_k is not None else [])
    return t + (' · ' + ', '.join(extra) if extra else '')


def rec_view(rec):
    """실험 기록 중 화면에 보일 것: 수·참거짓·글자·짧은 묶음(숫자 둘 정도)만."""
    out = {}
    for k, v in rec.items():
        if isinstance(v, (bool, np.bool_)): out[k] = bool(v)
        elif isinstance(v, (int, float, np.integer, np.floating)): out[k] = round(float(v), 4) if isinstance(v, (float, np.floating)) else int(v)
        elif isinstance(v, str): out[k] = v[:40]
        elif isinstance(v, tuple) and len(v) <= 3 and all(isinstance(x, (bool, int, float, np.integer, np.floating, np.bool_)) for x in v): out[k] = [x if isinstance(x, bool) else float(x) for x in v]
    return out


def scene(name, noise_seed=None, hold_k=None, rec=None):
    if name in ('01', '02', '03', '04', '05', '07', '10', '11', '12'):          # 장면 + 스크립트 제어기가 있는 실험(EXP06은 빨리감기가 끼어 여기서 못 본다)
        import importlib
        E = importlib.import_module(f'origo.experiments.exp{name}'); sc = E.build(); sc['puppet'].noise_seed = noise_seed
        if hold_k is not None: sc['world'].core.set_params({'hold_k': hold_k})
        return sc, E.script(sc, {} if rec is None else rec), [sc['puppet']]
    if name == '09':                                         # 두 개체: 개체 0이 0.5초마다 짧게 말한다
        from origo.w_world.world import World
        from origo.i_interface.puppet import Puppet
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
    ap = argparse.ArgumentParser(); ap.add_argument('exp', nargs='?', default='01', choices=EXPS); ap.add_argument('--offscreen', action='store_true')
    ap.add_argument('--web', default=None, help='[HOST:]PORT')
    ap.add_argument('--sim', type=float, default=3600.0); ap.add_argument('--speed', type=float, default=1.0)
    ap.add_argument('--noise-seed', type=int, default=None); ap.add_argument('--hold-k', type=float, default=None)
    ap.add_argument('--size', default='960x540', help='화면 크기 WxH(클수록 선명하고 렌더가 무겁다)')
    a = ap.parse_args()
    rec = {}; sc, gen, puppets = scene(a.exp, a.noise_seed, a.hold_k, rec)
    obs = dict(mode='offscreen' if a.offscreen or a.web else 'window', title=title(a.exp, a.noise_seed, a.hold_k), choices=[[k, title(k)] for k in EXPS], size=tuple(int(x) for x in a.size.lower().split('x')))
    if a.web:
        host, _, port = a.web.rpartition(':'); obs['stream'] = (host or '127.0.0.1', int(port))
    obs['cam0'] = side_view(sc['world'])
    r = Runner(sc['world'], render=True, sound=True, b_procs=False, fake=None, observer=obs, agent_slots=2)   # 2: 가장 많은 개체(EXP09)
    run = dict(gen=gen, puppets=puppets, rec=rec, script='running', name=a.exp, home=obs['cam0'])
    def driver():
        if run['script'] == 'running':
            try: next(run['gen'])
            except StopIteration: run['script'] = 'done'
        return np.stack([p.apply() for p in run['puppets']])
    def on_world(w):                                 # 되돌리기: 스크립트는 옛 세계를 들고 있어 멈추고, 꼭두각시는 새 세계에서 손을 그 자리에 둔다
        run['script'] = 'stopped'
        for p in run['puppets']:
            p.w = w
            for h in range(2): p.hold(h)
    def on_restart(name=None):                       # 처음부터(이름이 있으면 그 실험으로): 장면을 다시 만든다
        run['name'] = name or run['name']; run['rec'] = {}
        sc2, run['gen'], run['puppets'] = scene(run['name'], a.noise_seed, a.hold_k, run['rec']); run['script'] = 'running'; run['home'] = side_view(sc2['world'])
        return sc2['world']
    r.driver = driver; r.speed = a.speed; r.on_world = on_world; r.on_restart = on_restart
    r.status_extra = lambda: dict(script=run['script'], rec=rec_view(run['rec']), scene=run['name'], title=title(run['name'], a.noise_seed, a.hold_k), home=run['home'])
    try: r.run(a.sim, realtime=True)
    finally: r.close()
    print('ok', r.w.clock.time)
