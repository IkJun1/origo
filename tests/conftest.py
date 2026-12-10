import os, sys
import numpy as np
import pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'src'), os.path.join(ROOT, 'bench')]


@pytest.fixture
def small_world():
    """지형 + 개체 2명(오른손에 돌) + 돌·상자 몇 개. 빠른 시험용."""
    from origo.w_world.world import World
    w = World(seed=0, threads=4)
    rng = np.random.default_rng(1)
    for k in range(2):
        w.add_agent(3 * np.cos(k * np.pi), 3 * np.sin(k * np.pi), k * np.pi + np.pi / 2)
    for k in range(2):
        P = np.zeros((1, 7), np.float32); R = np.zeros(1, np.uint32); A = np.zeros(1, np.uint8)
        w.core.poses_into(np.array([w.agents[k]['hand'][1]], np.uint32), P, R, A)
        pts = rng.normal(0, 0.015, (24, 3)); pts[:, 2] -= pts[:, 2].max()
        w.add_object('granite', 'hull', pts, P[0, :3] + [0, 0, -0.082], sleep_allowed=False)
        w.core.grip(k, 1)
    for i in range(20):
        w.add_object('granite', 'hull', rng.normal(0, 0.02, (24, 3)), [rng.uniform(-6, 6), rng.uniform(-6, 6), 0.2])
        w.add_object('granite', 'box', [0.08, 0.05, 0.03], [rng.uniform(-6, 6), rng.uniform(-6, 6), 0.1])
    return w


def run(w, n, t0=0.0):
    from origo.i_interface import scripted
    for c in range(n):
        cmd = np.stack([scripted.command(k, t0 + c * 0.01)[0] for k in range(len(w.agents))])
        w.control_tick(cmd)
