"""실험 장면의 공통 부품: 개체 앞 작업대, 돌 모양, 휘두르기 동작(L2, B 명령으로 풀어 냄)."""
import numpy as np
from ..w_world.world import World
from ..i_interface.puppet import Puppet, minjerk
from ..o_optics.scene import quat_mat
from ..i_interface import body_spec as bs

BENCH_TOP = 0.70          # 작업대 윗면 높이(어깨 1.35 m에서 팔이 닿는 높이)


def bench(w, x=0.40, y=-0.10, half=(0.20, 0.30), material='wood', top=BENCH_TOP):
    hz = top / 2
    return w.add_object(material, 'box', [half[0], half[1], hz], [x, y, hz], static=True)


def prism(bottom, top, h, rng=None, jitter=0.0):
    """아래 직사각형(가로, 세로)과 위 직사각형을 높이 h로 잇는 볼록 점 구름(물체 좌표, 원점 = 바닥 중심)."""
    (bx, by), (tx, ty) = bottom, top
    P = np.array([[sx * bx / 2, sy * by / 2, 0] for sx in (-1, 1) for sy in (-1, 1)] + [[sx * tx / 2, sy * ty / 2, h] for sx in (-1, 1) for sy in (-1, 1)], float)
    if rng is not None and jitter: P += rng.normal(0, jitter, P.shape)
    return P


def cobble(rng, r, n=40, flat=0.8):
    P = rng.normal(0, 1, (n, 3)); P /= np.linalg.norm(P, axis=1, keepdims=True); P *= r; P[:, 2] *= flat
    return P


def lowest_point(w, obj):
    V, _ = w.mesh_world(obj); return V[np.argmin(V[:, 2])]


def strike(p, h, tool_point, target, d=(0, 0, -1), speed=3.0, run=0.30, acc=0.12, settle=0.6):
    """L2 휘두르기: 쥔 도구의 점 tool_point(세계, 지금)를 target으로 방향 d, 속도 speed로 친다(MANIPULATION_LEVELS 2절).
    도구 점의 손 기준 위치를 고정으로 보고 손 목표 궤적을 B 명령으로 낸다."""
    d = np.asarray(d, float); d /= np.linalg.norm(d)
    x, q, _ = p.hand_pose(h); off = np.asarray(tool_point, float) - x
    start = np.asarray(target, float) - d * run - off
    yield from p.goto(h, start, q=q, T=0.5)
    yield from p.wait(settle)
    t_acc = 2 * acc / speed; T = t_acc + (run - acc) / speed + 0.05 / speed; t = 0.0
    while t < T:
        sd, sv = (0.5 * speed / t_acc * t * t, speed / t_acc * t) if t < t_acc else (acc + speed * (t - t_acc), speed)
        p.set_hand(h, start + d * sd, d * sv, q); yield; t += 0.01
    p.set_hand(h, start + d * (run - 0.05), q_world=q)       # 맞힌 뒤 손을 되돌린다(새 조각을 짓누르지 않는다)
    yield from p.wait(0.3)


def box_bowl(a=0.28, H=0.14, t=0.01):
    """네모 그릇: 속 a × a × H(바닥 두께 t, 벽 두께 t). (볼록 부품 점 구름 5개, 속 점 구름) — 몸체 좌표, 바닥 밑면 z = 0."""
    def box(lo, hi): return np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])], float)
    h, o = a / 2, a / 2 + t
    parts = [box([-o, -o, 0], [o, o, t]), box([-o, -o, t], [-h, o, t + H]), box([h, -o, t], [o, o, t + H]),
             box([-h, -o, t], [h, -h, t + H]), box([-h, h, t], [h, o, t + H])]
    return parts, box([-h, -h, t], [h, h, t + H])
