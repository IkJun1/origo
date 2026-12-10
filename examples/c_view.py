"""C 쪽 예제(화면): 관측만 보고 움직이는 작은 C를 브라우저로 본다. 학습은 없다(C 저장소가 brain을 바꿔 끼운다).
돌리기: PYTHONPATH=src python examples/c_view.py [--port 8000] [--agents 2] [--nature] [--seed 0]  → http://127.0.0.1:8000/
화면에서 t 따라가기, c 개체 눈, 스페이스 정지, n·b 배속. 오른쪽 'C' 패널에 C가 env.show로 보낸 값이 보인다. Ctrl-C로 끝낸다."""
import argparse
import numpy as np
from origo.b_body.env import Env
from origo.b_body import contract_c as CC


def brain(obs, mem):
    """관측 → 행동. 앞으로 걷다가 막히면(앞 속도가 명령의 30% 밑으로 1초) 돌아서고, 걸으며 고개를 좌우로 돌려 둘러본다."""
    n = len(obs); a = CC.still(n); t = int(obs['tick'][0]) * 0.002
    vx = obs['proprio'][:, 0]; turn = np.maximum(mem.get('turn', np.zeros(n)) - 0.01, 0.0)
    mem['slow'] = np.where((turn > 0) | (vx >= 0.3), 0.0, mem.get('slow', np.zeros(n)) + 0.01)   # 걷기 명령 중 느린 시간
    mem['turn'] = turn = np.where(mem['slow'] > 1.0, 1.5, turn)                                  # 막히면 1.5초 동안 돈다
    a['torso'][:, 0] = np.where(mem['turn'] > 0, 0.0, 1.0); a['torso'][:, 2] = np.where(mem['turn'] > 0, 1.2, 0.0)
    a['gaze_yaw'] = 0.9 * np.sin(0.8 * t + np.arange(n))                                       # 고개 좌우: Env(head_turn=True)일 때만 돈다(A144)
    return a


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--port', default='8000'); ap.add_argument('--agents', type=int, default=2)
    ap.add_argument('--nature', action='store_true'); ap.add_argument('--seed', type=int, default=0); a = ap.parse_args()
    env = Env(seed=a.seed, n_agents=a.agents, nature=a.nature, sound=False, view=a.port); mem = {}
    print(f'http://127.0.0.1:{str(a.port).rpartition(":")[2]}/')
    try:
        obs = env.reset()
        while True:
            obs = env.step(brain(obs, mem))
            if obs['tick'][0] % 500 == 0:                     # 1초마다 패널 값
                env.show({'모의 시간(s)': obs['tick'][0] * 0.002, '앞 속도(m/s)': float(obs['proprio'][0, 0]), '배고픔': float(obs['body'][0, 0]),
                          '하는 일': '돌기' if mem['turn'][0] > 0 else '걷기', '닿은 칸': int((obs['touch'][0, :, 0] > 1.0).sum())})
    except KeyboardInterrupt: pass
    finally: env.close()
