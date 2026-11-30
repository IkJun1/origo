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


def strike(p, h, tool_point, target, d=(0, 0, -1), speed=3.0, run=0.30):
    """L2 휘두르기(B 실행기, B_REQUIREMENTS BM3): 쥔 도구의 점 tool_point(세계, 지금)를 target으로 방향 d, 속도 speed로 친다.
    이 함수는 C 대용이다: 정답에서 겨냥 점·방향(몸통 기준)과 도구 점(손 기준)을 어림해 넘기고, 궤적은 B가 자기 몸 감각으로 만든다."""
    from ..b_body import l2 as L2
    d = np.asarray(d, float); d /= np.linalg.norm(d); off = p.in_hand(tool_point, h); _, q, _ = p.hand_pose(h)
    yield from p.goto(h, np.asarray(target, float) - d * run, q=q, T=0.5, tool_point=tool_point)   # C 대용이 눈으로 보며 날을 준비 자리에(L1)
    yield from p.wait(0.3)
    yield from p.l2(L2.SWING, [*p.to_body(target), *p.dir_body(d), speed, run, *off], h)          # 휘두르기는 B(준비 이동이 거의 0)
    yield from p.wait(0.3)

def box_bowl(a=0.28, H=0.14, t=0.01):
    """네모 그릇: 속 a × a × H(바닥 두께 t, 벽 두께 t). (볼록 부품 점 구름 5개, 속 점 구름) — 몸체 좌표, 바닥 밑면 z = 0."""
    def box(lo, hi): return np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])], float)
    h, o = a / 2, a / 2 + t
    parts = [box([-o, -o, 0], [o, o, t]), box([-o, -o, t], [-h, o, t + H]), box([h, -o, t], [o, o, t + H]),
             box([-h, -o, t], [h, -h, t + H]), box([-h, h, t], [h, o, t + H])]
    return parts, box([-h, -h, t], [h, h, t + H])


def launch_dir(R, T, speed, g=9.81):
    """R에서 T로 speed로 던질 때의 낮은 포물선 방향(단위 벡터). 닿지 못하면 45°."""
    d = np.asarray(T, float) - np.asarray(R, float); dx = float(np.hypot(d[0], d[1])); dz = float(d[2]); h = d[:2] / max(dx, 1e-9)
    disc = speed ** 4 - g * (g * dx * dx + 2 * dz * speed * speed)
    th = np.arctan2(speed * speed - np.sqrt(disc), g * dx) if disc >= 0 else np.pi / 4
    return np.array([h[0] * np.cos(th), h[1] * np.cos(th), np.sin(th)])


def throw(p, h, obj_point, release, target, speed=6.0, run=0.35, executor=True):
    """L2 던지기(B 실행기, BM3): 쥔 물체의 점 obj_point(세계, 지금)가 release를 speed로 지나며 target으로 날아가게 던진다.
    C 대용: 놓는 점·방향(낮은 포물선, launch_dir)은 몸통 기준, 물체 점은 손 기준으로 넘긴다. 가속·놓기·되돌리기는 B 실행기가 한다."""
    from ..b_body import l2 as L2
    if not executor: yield from _throw_l1(p, h, obj_point, release, target, speed, run); return
    d = launch_dir(release, target, speed); off = p.in_hand(obj_point, h); _, q, _ = p.hand_pose(h)
    yield from p.goto(h, np.asarray(release, float) - d * run, q=q, T=0.6, tool_point=obj_point)   # C 대용이 물체를 준비 자리에(L1)
    yield from p.wait(0.3)
    yield from p.l2(L2.THROW, [*p.to_body(release), *p.dir_body(d), speed, run, *off], h)


def _throw_l1(p, h, obj_point, release, target, speed=6.0, run=0.35):
    """C 대용의 L1 던지기(B 실행기 전의 꼴, EXP07: 실행기 던지기로 바꾸면 사체가 떨어지는 자리가 달라져 도살이 통과하지 못했다. ARCHITECTURE 15.12절)."""
    d = launch_dir(release, target, speed)
    x, q, _ = p.hand_pose(h); off = np.asarray(obj_point, float) - x
    start = np.asarray(release, float) - d * run - off
    yield from p.goto(h, start, q=q, T=0.6)
    yield from p.wait(0.3)
    T_acc = 2 * run / speed; n = int(np.ceil(T_acc / 0.01)); released = False
    for i in range(1, n + 8):
        t = min(i * 0.01, T_acc); s_ = 0.5 * speed / T_acc * t * t if i * 0.01 <= T_acc else run + speed * (i * 0.01 - T_acc)
        v = speed / T_acc * t if i * 0.01 <= T_acc else speed
        p.set_hand(h, start + d * s_, d * v, q)
        if not released and (i + 1) * 0.01 >= T_acc: p.release(h); released = True
        yield
    x, _, _ = p.hand_pose(h); yield from p.goto(h, x - d * 0.1, q=q, T=0.4)
