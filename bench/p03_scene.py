"""P03 기준 장면(REQUIREMENTS P03): 개체 8명, 깨어 있는 물체 200(쥔 돌 8 포함), 잠든 물체 5,000, 흐르는 물 1곳(야영지 밖 샘 20 kg/s)."""
import time
import numpy as np
from origo.w_world.world import World
from origo.w_world import terrain
from origo.i_interface import body_spec as bs, scripted

AGENT_R = 3.0


def build(seed=0, threads=8, n_sleep=5000, n_awake=192, hull_radius=0.0, linear_cast=True, settle_s=2.0, n_agents=8):
    t0 = time.perf_counter()
    w = World(seed, threads, hull_radius=hull_radius, linear_cast=linear_cast)
    rng = np.random.default_rng(seed + 1)
    Ra = AGENT_R * max(1.0, n_agents / 8)                                        # P05 재기(32명): 둘레 간격을 8명 때와 같게
    for k in range(n_agents):
        a = 2 * np.pi * k / n_agents; w.add_agent(Ra * np.cos(a), Ra * np.sin(a), a + np.pi / 2)
    # 오른손 손바닥(−z 면) 바로 아래에 돌: 손바닥에서 2 mm(쥐기 거리 5 mm 안)
    held = []
    for k in range(n_agents):
        hand = w.agents[k]['hand'][1]; P = np.zeros((1, 7), np.float32); R = np.zeros(1, np.uint32); A = np.zeros(1, np.uint8)
        w.core.poses_into(np.array([hand], np.uint32), P, R, A)
        pts = rng.normal(0, 0.015, (24, 3)); pts[:, 2] -= pts[:, 2].max()
        held.append(w.add_object('granite', 'hull', pts, P[0, :3] + [0, 0, -bs.HAND['half'][2] - 0.002], sleep_allowed=False))
    for k in range(n_agents): w.core.grip(k, 1)
    for i in range(n_awake):
        ang, rad = rng.uniform(0, 2 * np.pi), rng.uniform(0.5, 6.0); x, y = rad * np.cos(ang), rad * np.sin(ang)
        if i < 92: w.add_object('granite', 'hull', rng.normal(0, rng.uniform(0.01, 0.03), (24, 3)), [x, y, 0.15], sleep_allowed=False)
        elif i < 152: L = rng.uniform(0.005, 0.02); w.add_object('granite', 'box', [L, L * 0.7, L * 0.4], [x, y, 0.05], sleep_allowed=False)
        else: w.add_object('wood', 'capsule', [rng.uniform(0.2, 0.6), rng.uniform(0.01, 0.025)], [x, y, 0.06], q=[0.7071068, 0.7071068, 0, 0], sleep_allowed=False)
    sleepers = []
    while len(sleepers) < n_sleep:
        x, y = rng.uniform(-60, 60, 2)
        if np.hypot(x, y) < terrain.CAMP_R + 2: continue
        a = rng.uniform(0.05, 0.15); half = [a, a * rng.uniform(0.6, 1.0), a * rng.uniform(0.4, 0.8)]
        sleepers.append(w.add_object('granite', 'box', half, [x, y, terrain.height_at(w.H, x, y) + half[2] + 0.02]))
    w.water.add_spring(20.0, 6.0, 20.0)      # 흐르는 물 1곳: 야영지 밖 굴곡진 지형으로 흘러내린다
    w.core.optimize()
    # 잠든 물체는 실제로 내려앉아 잠들게 한다(공중에 뜬 채 재우지 않는다)
    hold = np.stack([scripted.command(k, 0.0)[0] for k in range(n_agents)]); hold[:, 0:3] = 0; hold[:, 6:9] = scripted.READY[1]; hold[:, 20:23] = 0
    for _ in range(int(settle_s / 0.01)): w.control_tick(hold)
    asleep = sum(not w.core.is_active(w.objects[o]['body']) for o in sleepers)
    return w, dict(held=held, sleepers=sleepers, build_s=time.perf_counter() - t0, asleep_after_settle=asleep)
