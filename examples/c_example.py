"""C 쪽 예제(B_REQUIREMENTS BI5): A+B를 띄워 두 개체를 100틱(1초) 걷게 하고 관측을 읽는다. 보상은 몸 안 신호에서 C가 정한다.
돌리기: PYTHONPATH=src python examples/c_example.py [--render]"""
import sys
import numpy as np
from origo.b_body.env import Env
from origo.b_body import contract_c as CC


def main(render=False, ticks=100):
    env = Env(seed=0, n_agents=2, render=render, sound=render)
    obs = env.reset()
    for t in range(ticks):
        a = CC.still(2); a['torso'][:, 0] = 1.0                  # 앞으로 1 m/s
        a['hand_x'][:] = [[0.3, 0.25, 0.0], [0.3, -0.25, 0.0]]; a['stiff'][:] = 1.0   # 손을 몸 앞에
        obs = env.step(a)
    env.close()
    return obs


if __name__ == '__main__':
    o = main(render='--render' in sys.argv)
    print('tick', o['tick'], 'torso vx', o['proprio'][:, 0], 'hunger', o['body'][:, 0], 'alive', o['body'][:, 7], 'rejected', o['rejected'])
