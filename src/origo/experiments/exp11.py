"""EXP11 묶기(REQUIREMENTS 4절, S05 K04 S04): 돌날을 자루에 묶어 쓴다. 과하중이면 풀린다.
작업대 위에 나무 자루(22 × 2.4 × 2.4 cm), 자루 +x 끝 위에 얹힌 부싯돌 날(쐐기, 5.5 × 4 cm, 2 cm 내밂, 날은 +x 끝에서 y 방향), 풀 끈, 소켓에 세운 나무 널.
스크립트 제어기(B 명령만): 끈을 쥐고 날과 자루가 겹친 자리에 감는다(감기 명령) → 자루 가운데를 쥐어 든다(날이 따라온다) →
널 앞으로 가서 자루에 묶인 날로 널을 자른다(L2 누르며 움직이기, S04) → 날 끝을 작업대에 세게 눌러 묶음에 상한을 넘는 토크를 건다(풀린다).
버팀·풀림·끊어짐은 묶음 상한(끈의 인장 강도·감은 수·당긴 힘·지렛대, A47)과 Jolt 접촉이 정한다(장면 배치는 날을 자루에 얹어 둔 데서 시작한다)."""
import numpy as np
from ..w_world.world import World
from ..i_interface.puppet import Puppet, axis_angle, qmul
from ..i_interface import body_spec as bs
from .common import prism
from . import exp01, exp04
from .exp01 import step, TOP, STICK_AT, BENCH

HANDLE_AT = np.array([0.40, -0.25]); HANDLE = (0.22, 0.024, 0.024)
CORD_AT = np.array([0.44, -0.38])


def build(seed=0, threads=4, turns=3, pull=30.0, cord=(0.003, 0.16), static_handle=False):
    """cord: (굵기, 길이) m. static_handle: 자루를 움직이지 않게(묶음 강도 시험: 하중이 모두 묶음을 지난다)."""
    w = World(seed=seed, threads=threads, air=dict(half=8.0, height=6.0)); k = w.add_agent(*exp01.HOME)
    x0, x1, y0, y1 = BENCH
    w.add_object('granite', 'box', [(x1 - x0) / 2, (y1 - y0) / 2, TOP / 2], [(x0 + x1) / 2, (y0 + y1) / 2, TOP / 2], static=True)
    SX, SY, SH = 0.006, 0.04, 0.30
    for cx, cy, hx, hy in ((STICK_AT[0] - SX / 2 - 0.0055, STICK_AT[1], 0.005, SY / 2 + 0.01), (STICK_AT[0] + SX / 2 + 0.0055, STICK_AT[1], 0.005, SY / 2 + 0.01),
                           (STICK_AT[0], STICK_AT[1] - SY / 2 - 0.0055, SX / 2 + 0.0005, 0.005), (STICK_AT[0], STICK_AT[1] + SY / 2 + 0.0055, SX / 2 + 0.0005, 0.005)):
        w.add_object('granite', 'box', [hx, hy, 0.04], [cx, cy, TOP + 0.04], static=True)
    plank = w.add_object('wood', 'hull', prism((SX, SY), (SX, SY), SH), [*STICK_AT, TOP + 0.0005])
    w.add_object('granite', 'box', list(STOP_HALF), [*STOP_AT, TOP + STOP_HALF[2]], static=True)   # 멈춤 돌(과하중 시험)
    L, Wd, Hh = HANDLE
    handle = w.add_object('wood', 'hull', prism((L, Wd), (L, Wd), Hh), [*HANDLE_AT, TOP + 0.0005], static=static_handle)
    xe = HANDLE_AT[0] + L / 2 + 0.02; xb = xe - 0.055; z = TOP + 0.0005 + Hh + 0.0005          # 날: 자루 끝에서 2 cm 내밀고 3.5 cm 겹친다(무게 중심이 자루 위)
    yc = HANDLE_AT[1]; P = np.array([[xb, yc + y, zz] for y in (-0.02, 0.02) for zz in (z, z + 0.007)] + [[xe, yc + y, z + 0.002] for y in (-0.02, 0.02)])
    blade = w.add_object('flint', 'hull', P - [xe, HANDLE_AT[1], 0], [xe, HANDLE_AT[1], 0], sleep_allowed=False)
    Vb, _ = w.mesh_world(blade); edge = tuple(int(i) for i in np.nonzero(np.abs(Vb[:, 0] - Vb[:, 0].max()) < 1e-6)[0][:2])
    cord = w.add_object('fiber', 'hull', prism((cord[1], cord[0]), (cord[1], cord[0]), cord[0]), [*CORD_AT, TOP + 0.0005])
    p = Puppet(w, k)
    sc = dict(world=w, puppet=p, k=k, stick=plank, plank=plank, handle=handle, blade=blade, cord=cord, edge=edge, turns=turns, pull=pull)
    step(sc, p.wait(0.5))
    return sc


def lash(sc, rec, h=1):
    """끈을 쥐고 날과 자루가 겹친 자리 위로 가져가 감기 명령을 낸다."""
    w, p = sc['world'], sc['puppet']
    yield from exp01.pick(sc, rec, sc['cord'], h=h)
    if not rec['picked']: rec['binding'] = None; return
    x, q, _ = p.hand_pose(h); yield from p.goto(h, x + [0, 0, 0.1], q=q, T=0.5)
    Vb, _ = w.mesh_world(sc['blade']); Vh, _ = w.mesh_world(sc['handle'])
    P = np.array([(Vb[:, 0].min() + Vh[:, 0].max()) / 2, HANDLE_AT[1], Vh[:, 2].max()])     # 겹친 자리 가운데, 날 밑면 = 자루 윗면
    q = qmul(axis_angle([0, 0, 1], np.pi / 2), q)                          # 끈이 이음매를 가로지르게(날 쪽으로 내밀지 않게) 손을 90° 돌린다
    yield from p.goto(h, P + [0, 0, 0.12], q=q, T=1.0)
    Vc, _ = w.mesh_world(sc['cord']); x, q, _ = p.hand_pose(h); gap = Vc[:, 2].min() - (Vb[:, 2].max() + 0.002)
    yield from p.goto(h, x - [0, 0, gap], q=q, T=0.6)                    # 끈을 이음매 위에 얹듯 내린다(감긴 끈이 이음매에 남는다)
    x, q, _ = p.hand_pose(h)
    from ..o_optics.scene import quat_mat
    from ..b_body import l2 as L2                                          # 감기는 B 실행기(BM3)
    yield from p.l2(L2.WRAP, [*(quat_mat(np.asarray(q)[None])[0].T @ (P - x)), sc['turns'], sc['pull']], h)
    rec['binding'] = getattr(p, 'last_wrap', None)
    yield from p.wait(0.3)
    x, q, _ = p.hand_pose(h); yield from p.goto(h, x + [-0.1, 0.1, 0.1], q=q, T=0.6)


STOP_AT = np.array([0.62, -0.05]); STOP_HALF = (0.03, 0.04, 0.05)


def overload(sc, rec, push=0.12, h=1, reach=0.38):
    """날을 멈춤 돌(정적)의 −x 면에 대고 손 목표를 push만큼 안쪽에 둔다(미는 힘 ≈ 강성 × push, 상한 300 N).
    힘이 날에서 묶음을 거쳐 자루로 간다: 묶음 상한(180 N)을 넘으면 풀린다.
    reach: 밀 때 손이 몸통 앞 이만큼(수평)에 오게 먼저 다가선다(A131: 톱질 자리에서 손만 뻗으면 0.55 m로 팔이 거의 곧아 300 N 가운데 85~133 N만 날에 갔다)."""
    w, p = sc['world'], sc['puppet']
    def edge_mid():
        V, _ = w.mesh_world(sc['blade']); return (V[rec['edge'][0]] + V[rec['edge'][1]]) / 2
    face = np.array([STOP_AT[0] - STOP_HALF[0], STOP_AT[1], TOP + 0.05])
    x, q, _ = p.hand_pose(h); yield from p.goto(h, x + [-0.05, 0, 0.10], q=q, T=0.6)   # 먼저 날을 잘린 널에서 빼서 든다(실행기 톱질은 날이 널에 닿은 채 끝난다)
    x, q, _ = p.hand_pose(h); hand_at = face - [0.02, 0, 0] - (edge_mid() - x)        # 밀기 시작할 손 자리
    yield from exp01.route(p, (hand_at[0] - reach, hand_at[1] + bs.SHOULDER['y'], 0.0))
    x, q, _ = p.hand_pose(h); yield from p.goto(h, face - [0.08, 0, 0], q=q, T=1.0, tool_point=edge_mid())   # 날 끝을 면 높이로(손을 면 높이에 두면 손 밑의 자루가 작업대 윗면에 끌려 쥐기가 풀렸다, A131)
    from ..b_body import l2 as L2                                          # 밀기는 B 누르며 움직이기 실행기(BM3): 날 끝을 +x로 K × (2 cm + push), 구동기 상한 300 N
    F = min(bs.DRIVE['Fmax'], L2.K * (0.02 + push)); rel0 = blade_in_handle(w, sc)
    for _try in range(3):                                                  # C 대용: 안 풀렸으면 물러나 날을 다시 보고 다시 민다(실행 잡음에 빗나간다)
        if _try: x, q, _ = p.hand_pose(h); yield from p.goto(h, x - [0.08, 0, 0], q=q, T=0.6)
        x, q, _ = p.hand_pose(h); off = edge_mid() - x
        yield from p.goto(h, face - [0.02, 0, 0] - off, q=q, T=0.8)
        for _ in p.l2(L2.PRESS, [*p.to_body(face), 0, 0, 0, F, 1.5, 1, *p.in_hand(edge_mid(), h), *p.dir_body([1.0, 0, 0]), 0], h):
            yield
            if not w.binding_alive(rec['binding']): break
        if not w.binding_alive(rec['binding']) or p.held(h) is None: break
    rec['overload_released'] = not w.binding_alive(rec['binding'])
    x, q, _ = p.hand_pose(h); yield from p.goto(h, x - [0.10, 0, -0.05], q=q, T=0.6); yield from p.wait(1.0)
    rec['mode'] = w.bindings[rec['binding']]['mode']; rec['blade_shift'] = float(np.linalg.norm(blade_in_handle(w, sc) - rel0))


def grip_handle(sc, rec, back=0.05, h=1):
    """자루를 날 반대쪽 끝에서 back 안쪽을 위에서 쥔다(이음매 위의 끈·날을 손바닥이 건드리지 않게)."""
    w, p = sc['world'], sc['puppet']
    V, _ = w.mesh_world(sc['handle']); top = V[:, 2].max(); xy = np.array([V[:, 0].min() + back, V[:, 1].mean()])
    qd = np.asarray(p.torso()[1], float); x0 = np.array([xy[0], xy[1], top + bs.HAND['half'][2] + 0.06])
    yield from p.goto(h, x0, q=qd, T=0.8)
    for i in range(1, 121):
        p.set_hand(h, x0 - [0, 0, 0.075 * i / 120], [0, 0, -0.0625], qd); p.grip(h); yield
        if p.held(h) == w.objects[sc['handle']]['body']: break
        if p.held(h) is not None: p.release(h)
    p.hold(h); yield from p.wait(0.1)
    rec['picked'] = p.held(h) == w.objects[sc['handle']]['body']


def blade_in_handle(w, sc):
    """자루 좌표에서 본 날 중심(m). 밀기 전후 차이가 이음이 실제로 풀렸는가다(꼭짓점 거리는 묶인 채로도 2 cm라 못 쓴다, A124·A132)."""
    Rh, xh = w.body_frame(sc['handle']); return Rh.T @ (w.body_frame(sc['blade'])[1] - xh)


def script(sc, rec):
    """EXP11 전체: 묶기 → 자루 쥐기 → 널 자르기 → 과하중."""
    w, p = sc['world'], sc['puppet']
    rec['edge'] = sc['edge']
    yield from exp01.route(p, (BENCH[0] - 0.22, HANDLE_AT[1] + 0.22, 0.0))
    yield from lash(sc, rec)
    if rec.get('binding') is None: return
    yield from grip_handle(sc, rec)
    if not rec['picked']: return
    rec['bound_before_cut'] = w.binding_alive(rec['binding'])
    x, q, _ = p.hand_pose(1); yield from p.goto(1, x + [0, 0, 0.12], q=q, T=0.5)
    tx = p.torso()[0]; yield from p.goto(1, [tx[0] + 0.15, x[1], x[2] + 0.12], q=q, T=0.8)   # 도구를 몸 쪽으로 당겨 들고 걷는다(긴 도구가 널을 쓸지 않게)
    yield from exp01.route(p, (BENCH[0] - 0.34, STICK_AT[1] + 0.18, 0.0))     # 널 앞 뒤로 물러선 자리: 도구 길이만큼 손이 날보다 뒤에 있다
    yield from exp01.saw(sc, rec, sc['blade'], strokes=300, press=0.03, amp=0.03, force=45.0)     # 자루 끝을 쥐어 손이 날에서 멀다: 옛 스크립트는 손 목표를 3 cm 깊이(실제 미는 힘 약 45 N). B 실행기는 힘을 바로 준다
    rec['bound_after_cut'] = w.binding_alive(rec['binding']); rec['held_after_cut'] = p.held(1) == w.objects[sc['handle']]['body']
    if rec.get('cut_s') is None: return
    yield from overload(sc, rec)
