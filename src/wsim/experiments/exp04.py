"""EXP04 건축(REQUIREMENTS 4절): 자른 재료를 쌓고 결합해 하중을 버틴다. 하중이 넘으면 무너진다.
개체 하나가 작업대 앞에 선다. 오른손에 날 있는 부싯돌 조각(EXP01이 만드는 것과 같은 꼴). 작업대 위에 소켓에 세운 나무 널,
받침돌(정적), 풀 끈, 가벼운 돌과 무거운 돌. 스크립트 제어기(B 명령만): 널을 잘라(S04) → 떨어진 토막을 받침돌 위에 끝이 내밀게 얹고(쌓기) →
끈으로 감아 묶고(K04 감기 결합) → 내민 끝에 가벼운 돌(버틴다), 다음에 무거운 돌(묶음이 풀려 무너진다)을 얹는다.
버팀·무너짐은 Jolt 접촉과 묶음 상한(끈의 인장 강도·감은 수·당긴 힘·지렛대)이 정한다."""
import numpy as np
from ..w_world.world import World
from ..i_interface.puppet import Puppet, axis_angle, qmul
from ..i_interface import body_spec as bs
from .common import prism
from . import exp01
from .exp01 import step, TOP, STICK_AT

SUPPORT = np.array([0.44, -0.25]); SUP_H = 0.08; SUP_HALF = (0.05, 0.03)
LIGHT_AT, HEAVY_AT, CORD_AT, LAY_AT = np.array([0.32, -0.40]), np.array([0.42, -0.08]), np.array([0.44, -0.38]), np.array([0.50, 0.03])


def build(seed=0, threads=4, turns=2, pull=20.0):
    w = World(seed=seed, threads=threads, air=dict(half=8.0, height=6.0)); k = w.add_agent(*exp01.HOME)
    x0, x1, y0, y1 = exp01.BENCH
    w.add_object('granite', 'box', [(x1 - x0) / 2, (y1 - y0) / 2, TOP / 2], [(x0 + x1) / 2, (y0 + y1) / 2, TOP / 2], static=True)
    SX, SY, SH = 0.006, 0.04, 0.30                             # 널 4 cm(y) × 0.6 cm(x) × 30 cm, 소켓 깊이 8 cm
    for cx, cy, hx, hy in ((STICK_AT[0] - SX / 2 - 0.0055, STICK_AT[1], 0.005, SY / 2 + 0.01), (STICK_AT[0] + SX / 2 + 0.0055, STICK_AT[1], 0.005, SY / 2 + 0.01),
                           (STICK_AT[0], STICK_AT[1] - SY / 2 - 0.0055, SX / 2 + 0.0005, 0.005), (STICK_AT[0], STICK_AT[1] + SY / 2 + 0.0055, SX / 2 + 0.0005, 0.005)):
        w.add_object('granite', 'box', [hx, hy, 0.04], [cx, cy, TOP + 0.04], static=True)
    plank = w.add_object('wood', 'hull', prism((SX, SY), (SX, SY), SH), [*STICK_AT, TOP + 0.0005])
    support = w.add_object('granite', 'box', [*SUP_HALF, SUP_H / 2], [*SUPPORT, TOP + SUP_H / 2], static=True)
    light = w.add_object('granite', 'box', [0.025, 0.025, 0.025], [*LIGHT_AT, TOP + 0.026])            # 약 0.33 kg
    heavy = w.add_object('granite', 'box', [0.06, 0.06, 0.06], [*HEAVY_AT, TOP + 0.061])               # 약 4.6 kg
    p = Puppet(w, k)
    # 오른손: 날 반대쪽 2 cm만 손바닥 아래에 든 얇은 쐐기 조각(날은 손 −y 면 밖 1.5 cm, 쐐기각 약 8°)
    x, q, _ = p.hand_pose(1); hy = bs.HAND['half'][1]; z0 = x[2] - bs.HAND['half'][2] - 0.006
    ye = x[1] - hy - 0.015
    P = np.array([[xx, ye, z0 + 0.0025] for xx in (-0.02, 0.02)] + [[xx, ye + 0.035, z] for xx in (-0.02, 0.02) for z in (z0, z0 + 0.005)])
    flake = w.add_object('flint', 'hull', P - [x[0], 0, 0], [x[0], 0, 0], sleep_allowed=False)
    w.core.grip(k, 1)
    # 끈(3 mm × 3 mm × 16 cm): 받침돌 옆 작업대 위
    cord = w.add_object('fiber', 'hull', prism((0.16, 0.003), (0.16, 0.003), 0.003), [*CORD_AT, TOP + 0.0005])
    V = w.geom.get(flake)['V']; Vw, _ = w.mesh_world(flake)
    edge = tuple(int(i) for i in np.nonzero(np.abs(Vw[:, 1] - ye) < 1e-6)[0][:2])
    sc = dict(world=w, puppet=p, k=k, stick=plank, plank=plank, support=support, light=light, heavy=heavy, flake=flake, cord=cord, turns=turns, pull=pull)
    step(sc, p.wait(0.5))
    sc['edge'] = edge
    return sc


def hold_top(sc, rec, h=0):
    """왼손 손바닥을 널 위끝 위에서 내려 쥔다."""
    w, p = sc['world'], sc['puppet']
    V, _ = w.mesh_world(sc['plank']); top = V[:, 2].max(); c = V[V[:, 2] > top - 1e-3].mean(0)
    q = np.asarray(p.torso()[1], float)
    yield from p.goto(h, [c[0], c[1], top + bs.HAND['half'][2] + 0.06], q=q, T=0.8)
    x0 = np.array([c[0], c[1], top + bs.HAND['half'][2] + 0.06])
    for i in range(1, 121):
        p.set_hand(h, x0 - [0, 0, 0.075 * i / 120], [0, 0, -0.06], q); p.grip(h); yield
        if p.held(h) == w.objects[sc['plank']]['body']: break
    p.hold(h); rec['held_top'] = p.held(h) == w.objects[sc['plank']]['body']


def beam_state(w, o):
    """토막의 높이(가장 낮은 점)와 기울기(긴 축과 수평면의 각, rad)."""
    V, _ = w.mesh_world(o); X = V - V.mean(0); ax = np.linalg.eigh(X.T @ X)[1][:, -1]
    return float(V[:, 2].min()), float(np.arcsin(min(1.0, abs(ax[2]))))


def place_beam(sc, rec, piece, h=1, picked=False):
    """(쥔) 토막의 긴 축을 x로 돌려 받침돌 위에 얹는다: 받침 +x 모서리 밖으로 7 cm 내민다."""
    w, p = sc['world'], sc['puppet']
    if not picked:
        yield from exp01.pick(sc, rec, piece, h=h)
        if not rec['picked']: return
    x, q, _ = p.hand_pose(h); yield from p.goto(h, x + [0, 0, 0.12], q=q, T=0.5)
    # 토막의 긴 축 → x, 얇은 축 → z(납작하게)로 보내는 회전을 손에 건다(쥔 상대 자세는 그대로)
    V, _ = w.mesh_world(piece); X = V - V.mean(0); ev = np.linalg.eigh(X.T @ X)[1]; ax, th = ev[:, -1], ev[:, 0]
    if ax[0] < 0: ax = -ax
    th = th - (th @ ax) * ax; th /= np.linalg.norm(th)
    if th[2] < 0: th = -th
    Rr = exp01.frame_rot(ax, th, np.array([1.0, 0, 0]), np.array([0, 0, 1.0]))
    from ..o_optics.scene import quat_mat
    _, qh, _ = p.hand_pose(h); q1 = exp01.mat_quat(Rr @ quat_mat(np.asarray(qh)[None])[0])
    x, _, _ = p.hand_pose(h); yield from p.goto(h, x, q=q1, T=1.0)
    yield from p.wait(0.3)
    V, _ = w.mesh_world(piece); c = V.mean(0); x, _, _ = p.hand_pose(h); L = float(np.ptp(V[:, 0]))
    goal = np.array([SUPPORT[0] + SUP_HALF[0] + 0.07 - L / 2, SUPPORT[1], TOP + SUP_H + (c[2] - V[:, 2].min()) + 0.004])
    yield from p.goto(h, goal + [0, 0, 0.06] - (c - x), q=q1, T=0.8)
    yield from p.goto(h, goal - (c - x), q=q1, T=0.6)
    p.release(h); yield from p.wait(0.4)
    x, q, _ = p.hand_pose(h); yield from p.goto(h, x + [0, 0, 0.12], q=q, T=0.5)
    rec['beam'] = piece; rec['beam_placed'] = beam_state(w, piece)


def lash(sc, rec, h=1):
    """끈을 쥐고 받침 위 묶을 자리로 가져가 감기 명령(손 기준 점, 감은 수, 당기는 힘)을 낸다."""
    w, p = sc['world'], sc['puppet']
    yield from exp01.pick(sc, rec, sc['cord'], h=h)
    if not rec['picked']: rec['binding'] = None; return
    x, q, _ = p.hand_pose(h); yield from p.goto(h, x + [0, 0, 0.1], q=q, T=0.5)
    V, _ = w.mesh_world(rec['beam']); zb = V[:, 2].min()
    P = np.array([SUPPORT[0], SUPPORT[1], zb])                   # 토막 밑면과 받침 윗면이 닿는 자리
    x, q, _ = p.hand_pose(h)
    yield from p.goto(h, P + [0, -0.03, 0.12], q=q, T=1.0)
    x, q, _ = p.hand_pose(h)
    from ..o_optics.scene import quat_mat
    from ..b_body import l2 as L2                                          # 감기는 B 실행기(BM3)
    yield from p.l2(L2.WRAP, [*(quat_mat(np.asarray(q)[None])[0].T @ (P - x)), sc['turns'], sc['pull']], h)
    rec['binding'] = getattr(p, 'last_wrap', None)
    yield from p.wait(0.3)
    x, q, _ = p.hand_pose(h); yield from p.goto(h, x + [-0.1, 0.1, 0.1], q=q, T=0.6)


def load(sc, rec, stone, key, h=1, settle=3.0):
    """돌을 쥐어 토막의 내민 끝 위에 놓고 놓는다. settle초 뒤 묶음·토막 상태를 적는다."""
    w, p = sc['world'], sc['puppet']
    yield from exp01.pick(sc, rec, stone, h=h)
    if not rec['picked']: rec[key] = None; return
    x, q, _ = p.hand_pose(h); yield from p.goto(h, x + [0, 0, 0.15], q=q, T=0.6)
    Vb, _ = w.mesh_world(rec['beam']); end = Vb[np.argmax(Vb[:, 0])]
    Vs, _ = w.mesh_world(stone); cs = Vs.mean(0); x, _, _ = p.hand_pose(h)
    yb = float(Vb[Vb[:, 0] > end[0] - 0.05, 1].mean())                                   # 내민 끝의 실제 y(놓인 토막은 받침 줄에서 몇 cm 비킬 수 있다)
    goal = np.array([end[0] - 0.02, yb, Vb[:, 2].max() + (cs[2] - Vs[:, 2].min()) + 0.001])
    yield from p.goto(h, goal + [0, 0, 0.06] - (cs - x), q=q, T=0.8)
    yield from p.goto(h, goal - (cs - x), q=q, T=0.6)
    sb = w.objects[stone]['body']
    for _ in range(100):                                                                # 쥔 돌의 흔들림(±1 cm)이 잦아든 순간에 놓는다: 움직이는 채 놓으면 4.5 cm 폭 토막에서 굴러떨어졌다
        yield
        if np.linalg.norm(w.core.poses64(np.array([sb], np.uint32))[0][7:10]) < 0.02: break
    p.release(h); yield from p.wait(0.3)
    x, q, _ = p.hand_pose(h); yield from p.goto(h, x + [-0.05, 0, 0.12], q=q, T=0.5)
    yield from p.wait(settle)
    z, tilt = beam_state(w, rec['beam'])
    rec[key] = dict(binding=w.binding_alive(rec['binding']) if rec.get('binding') is not None else None, z=z, tilt=tilt,
                    stone_z=float(w.mesh_world(stone)[0][:, 2].min()))


def script(sc, rec, lash_it=True):
    w, p = sc['world'], sc['puppet']
    rec['edge'] = sc['edge']
    yield from exp01.route(p, (exp01.BENCH[0] - 0.22, STICK_AT[1] + 0.22, 0.0))
    yield from hold_top(sc, rec)                                  # 왼손으로 널 위끝을 잡는다(잘린 토막이 떨어지지 않게)
    if not rec['held_top']: return
    yield from exp01.saw(sc, rec, sc['flake'], strokes=300)
    if rec.get('cut_s') is None: return
    x, q, _ = p.hand_pose(1); yield from p.goto(1, x + [-0.05, 0, 0.1], q=q, T=0.5)
    yield from exp01.put_down(sc, 1, (0.10, 0.45))               # 조각은 작업대 밖 땅에
    top = w.body_obj[p.held(0)]; rec['cut_piece'] = top
    x, q, _ = p.hand_pose(0); yield from p.goto(0, x + [0, 0, 0.06], q=q, T=0.5)
    V, _ = w.mesh_world(top); x, _, _ = p.hand_pose(0); low = V[:, 2].min()
    yield from p.goto(0, [LAY_AT[0], LAY_AT[1], x[2] + 0.02], q=q, T=1.0)   # 빈 자리로 옮겨
    V, _ = w.mesh_world(top); x, q, _ = p.hand_pose(0)
    yield from p.goto(0, x - [0, 0, V[:, 2].min() - TOP - 0.03], q=q, T=0.6)   # 밑을 3 cm 위까지 내리고
    q1 = qmul(axis_angle([0, 1, 0], -np.pi / 2), q); x, _, _ = p.hand_pose(0)
    yield from p.goto(0, x, q=q1, T=1.2)                           # 쥔 채 손을 돌려 토막을 눕힌다(밑끝이 위로 돌아 작업대에 닿지 않는다)
    V, _ = w.mesh_world(top); x, _, _ = p.hand_pose(0)
    yield from p.goto(0, x - [0, 0, V[:, 2].min() - TOP - 0.01], q=q1, T=0.6)   # 누운 토막을 1 cm 위까지 내려
    p.release(0); x, q, _ = p.hand_pose(0); yield from p.goto(0, x + [0, 0, 0.10], q=q, T=0.4)   # 놓고 손을 곧게 든다
    yield from p.wait(1.0)
    x, q, _ = p.hand_pose(0); yield from p.goto(0, x + [-0.05, 0.05, 0.0], q=q, T=0.5)
    V, _ = w.mesh_world(top); spot, _ = exp01.stand_for(V.mean(0)[:2])
    yield from exp01.route(p, spot)
    yield from exp01.pick(sc, rec, top)
    if not rec['picked']: return
    x, q, _ = p.hand_pose(1); yield from p.goto(1, x + [0, 0, 0.12], q=q, T=0.5)
    yield from exp01.route(p, (exp01.BENCH[0] - 0.22, SUPPORT[1] + 0.22, 0.0))
    yield from place_beam(sc, rec, top, picked=True)
    if lash_it:
        yield from lash(sc, rec)
        if rec.get('binding') is None: return
    yield from load(sc, rec, sc['light'], 'light')
    yield from load(sc, rec, sc['heavy'], 'heavy')
