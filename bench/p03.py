"""P08 속도 회귀 시험(ARCHITECTURE 8.3절): P03 장면을 물리·렌더·소리 + B 흉내 8개 프로세스로 돌린다. 1초 안정 뒤 모의 10초.
실시간 대비 4.0배 미만이 두 번 연속이면 실패(종료 코드 1). 모듈별 타이머를 8.1절 표 단위(4배속 벽시계 ms/초)로 내고, 예산 1.5배를 넘으면 경고.
실행: ~/micromamba/envs/ws-a/bin/python bench/p03.py [--sim 10] [--no-render] [--no-b] [--no-fake] [--runs 2] [--b-spec basic]"""
import argparse, faulthandler, json, os, subprocess, sys, time
faulthandler.dump_traceback_later(int(os.environ.get("P03_HANG_S", "900")), exit=True)   # 멈추면 스택을 남기고 끝낸다
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(ROOT, 'src'), HERE]
import p03_scene
from origo.w_world.runner import Runner
from origo.o_optics.bus import E_BAD, E_CHECKED, TILE_REBUILDS, RENDER_GPU, RENDER_US, RENDER_FRAMES, RENDER_MAX_US, OBS_GPU, OBS_FRAMES

TARGET = 4.0
BUDGET = dict(jolt=300, contact_read=34, step_hook=60, ctl=40, shape_events=50, water=28, heat_fire=40, air=75, sound=30, frame=13)


def stormer(w, sleepers, n_tiles, rng, base):
    """깨우기 폭풍: 2초마다 서로 다른 16 m 타일 n개에서 잠든 물체 하나씩을 살짝 친다(12절 7·9.1절 8)."""
    from origo.o_optics.scene import TILE
    bodies = [w.objects[o]['body'] for o in sleepers]
    X = w.core.poses64(np.array(bodies, np.uint32)); tiles = {}
    for b, x in zip(bodies, X): tiles.setdefault((int(np.floor(x[0] / TILE)), int(np.floor(x[1] / TILE))), []).append(b)
    keys = sorted(tiles)
    def storm(tick):
        base(tick)
        if tick % 1000 == 0:
            for k in rng.choice(len(keys), min(n_tiles, len(keys)), replace=False):
                w.core.add_velocity(int(rng.choice(tiles[keys[k]])), np.array([0.3, 0, 0.5], np.float32))
    return storm


def kicker(w, rng):
    awake = [o['body'] for k, o in w.objects.items() if k >= 8 and o['kind'] in ('hull', 'box', 'capsule') and k < 200]
    def kick(tick):
        if tick % 125 == 0:                                 # 0.25초마다 10개를 친다
            for b in rng.choice(awake, 10, replace=False): w.core.add_velocity(int(b), np.array([*rng.uniform(-1, 1, 2), 1.0], np.float32))
    return kick


def once(a):
    w, info = p03_scene.build(threads=a.threads, n_agents=a.agents)
    r = Runner(w, render=not a.no_render, sound=True, b_procs=not a.no_b, e_every=30 if not a.no_render else 0, fake=None if a.no_fake else p03_scene_fake(), delay_ticks=a.delay,
               observer=dict(mode=a.observer) if a.observer else None, b_body=dict(seed=0, spec=a.b_spec, policy='scripted') if a.b_spec else None)
    r.kicks = kicker(w, np.random.default_rng(7))
    if a.storm: r.kicks = stormer(w, info['sleepers'], a.storm, np.random.default_rng(8), r.kicks)
    r.run(1.0)
    while a.observer and r.bus.ctr[OBS_FRAMES] < 30: r.run(0.1)        # 관찰자가 첫 장면(5,200개 메시·타일)을 다 만들 때까지
    r.t.clear(); r.bus.ctr[[RENDER_US, RENDER_FRAMES, RENDER_MAX_US]] = 0
    wall = r.run(a.sim, realtime=a.realtime)
    rtf = a.sim / wall
    TARGET_ = 1.0 if a.realtime else TARGET
    per = {k: v / a.sim * TARGET * 1e3 for k, v in r.t.items()}   # 4배속 벽시계 ms/초
    per['step_hook'] = per.get('step_hook', 0) - per.get('contact_read', 0)      # 코어 훅 시간에는 접촉 읽기가 들어 있다
    per['ctl'] = per.get('ctl_python', 0) + per.get('sense_build', 0)
    per['frame'] = per.get('frame_export', 0)
    warn = [k for k, b in BUDGET.items() if per.get(k, 0) > 1.5 * b]
    row = dict(rtf=rtf, ok=rtf >= TARGET_ * (0.98 if a.realtime else 1.0), realtime=a.realtime, sim_s=a.sim, wall_s=wall, build_s=info['build_s'], asleep_after_settle=info['asleep_after_settle'],
               ms_per_wall_s_at_4x={k: round(v, 1) for k, v in sorted(per.items())}, over_budget_x1_5=warn,
               wait_render_ms_per_sim_s=r.t.get('wait_render', 0) / a.sim * 1e3, wait_b_ms_per_sim_s=r.t.get('wait_b', 0) / a.sim * 1e3,
               gripped=int(sum(w.core.gripped(k, 1) >= 0 for k in range(a.agents))), agents=a.agents, rejected_cmds=r.rejected, active=int(len(w.core.active_ids())),
               e_bad=int(r.bus.ctr[E_BAD]), e_checked=int(r.bus.ctr[E_CHECKED]), tile_rebuilds=int(r.bus.ctr[TILE_REBUILDS]), render_gpu_mib=int(r.bus.ctr[RENDER_GPU]), render_ms_per_frame=r.bus.ctr[RENDER_US] / max(1, r.bus.ctr[RENDER_FRAMES]) / 1e3, render_max_ms=r.bus.ctr[RENDER_MAX_US] / 1e3,
               render=not a.no_render, b_procs=not a.no_b, fake=not a.no_fake, threads=a.threads, delay_ticks=a.delay, observer=a.observer, storm=a.storm,
               observer_gpu_mib=int(r.bus.ctr[OBS_GPU]), observer_frames=int(r.bus.ctr[OBS_FRAMES]), b_spec=a.b_spec)
    r.close()
    return row


def p03_scene_fake():
    from origo.w_world.runner import FAKE
    return FAKE


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--sim', type=float, default=10.0); ap.add_argument('--runs', type=int, default=2); ap.add_argument('--threads', type=int, default=8); ap.add_argument('--agents', type=int, default=8, help='개체 수(P08 판정은 8, P05 재기는 32)')
    ap.add_argument('--delay', type=int, default=20, help='B 명령 지연(틱)'); ap.add_argument('--observer', choices=['window', 'offscreen'], help='관찰자(창은 디스플레이나 xvfb-run 필요)'); ap.add_argument('--storm', type=int, default=0, help='2초마다 타일 n개를 깨운다'); ap.add_argument('--realtime', action='store_true', help='실시간 1배로 진행(관찰자 사용 조건)'); ap.add_argument('--no-render', action='store_true'); ap.add_argument('--no-b', action='store_true'); ap.add_argument('--no-fake', action='store_true')
    ap.add_argument('--b-spec', choices=['low', 'basic', 'human'], help='B 흉내 8개 대신 B 프로세스 하나(그 감각 사양, 스크립트 제어기: B BPF1·BPF3)')
    a = ap.parse_args()
    commit = subprocess.run(['git', 'rev-parse', '--short', 'HEAD'], capture_output=True, text=True, cwd=ROOT).stdout.strip()
    dirty = bool(subprocess.run(['git', 'status', '--porcelain', '--untracked-files=no'], capture_output=True, text=True, cwd=ROOT).stdout.strip())
    rows = []
    for i in range(a.runs):
        row = once(a); row.update(commit=commit, dirty=dirty, time=time.strftime('%Y-%m-%dT%H:%M:%S'), run=i)
        print(json.dumps(row, ensure_ascii=False)); rows.append(row)
        with open(os.path.join(HERE, 'history.jsonl'), 'a') as f: f.write(json.dumps(row, ensure_ascii=False) + '\n')
        if row['ok']: break
    sys.exit(0 if any(r['ok'] for r in rows) else 1)
