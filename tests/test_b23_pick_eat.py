"""땅의 고기를 쪼그려 손으로 집어 입으로 가져가 먹는다: C 계약(Env)만 쓴 순서 예시(human-mind 후속 11-2). 기준은 돌리기 전에 적었다:
사람 1명, 고기(10 × 6 × 4 cm)를 처음 자리 앞 0.45 m 땅에 둔다(장면은 사람에게서 0.4 m 넘게 둔다).
① 0.3 m/s로 0.5초 걸어 0.15 m 다가가고 0.3초 선다. ② 쪼그린다(1.5초). ③ 오른손(손바닥 = 손 −z 면이 아래, hand_q 단위)을 몸통 기준 (0.29, 0, 0.08)으로 0.8초.
④ 0.6초에 걸쳐 z −0.07까지 내리며 틱마다 쥐기 → 쥠(proprio grip)이 켜진다. ⑤ 입 앞 (0.20, 0, 0.68)으로 1.2초 → 입술 닿음(obs mouth 2번째 칸)이 1.
⑥ 먹기 2초 → 입에 든 질량(obs mouth 0번째 칸)의 합이 0보다 크다. 쪼그린 몸통 원점은 땅 위 0.15 m, 입은 몸통 기준 (0.18, 0, 0.57)이다."""
import numpy as np
from origo.b_body.env import Env
from origo.b_body import contract_c as CC

GRIP = sum(m for name, m in CC.PROPRIO[:[p[0] for p in CC.PROPRIO].index('grip')]) + 1   # 오른손(1) 쥠


def test_squat_pick_meat_and_eat():
    env = Env(seed=0, n_agents=1, render=False, sound=False, nature=False, birth=0, predators=0, scene=[dict(kind='meat', around=0, r=0.45, ang=0.0)])
    eaten, lips = 0.0, 0.0

    def step(n, walk=None, x=None, grip=0, eat=0):
        nonlocal eaten, lips
        for _ in range(n):
            a = CC.still(1); a['gaze'] = 1.0
            if walk is not None: a['torso'][0, 0] = walk
            else: a['posture'] = 1
            if x is not None: a['stiff'][0, 1] = 1.0; a['hand_x'][0, 1] = x
            a['grip'][0, 1] = grip; a['eat'] = eat
            o = env.step(a); eaten += float(o['mouth'][0, 0]); lips = float(o['mouth'][0, 2])
        return o

    try:
        env.reset()
        step(50, walk=0.3); step(30, walk=0.0)                                # ①
        step(150)                                                             # ②
        step(80, x=[0.29, 0.0, 0.08])                                         # ③
        for i in range(60): o = step(1, x=[0.29, 0.0, 0.08 - 0.15 * i / 60], grip=1)   # ④
        assert o['proprio'][0, GRIP] == 1
        step(120, x=[0.20, 0.0, 0.68]); assert lips == 1.0                    # ⑤
        step(200, x=[0.20, 0.0, 0.68], eat=1); assert eaten > 0, eaten       # ⑥
    finally:
        env.close()
