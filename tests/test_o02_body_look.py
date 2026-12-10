"""O02 몸 겉모습(A134): 충돌 형상은 그대로 두고 그리기만 사람(가죽옷)·토끼·사슴처럼 칠한다. 기준은 돌리기 전에 적었다:
- 모양 그대로(A2): 겉모습의 모든 꼭짓점이 충돌 형상(몸통·팔 캡슐, 손·토끼·사슴 상자) 겉면에서 1 mm 안이고, 겉넓이가 해석 형상 겉넓이의 2% 안이다
  (구멍 없음), 삼각형은 바깥에서 반시계로 감긴다. 선 몸통, 쪼그린 몸통(0.4 m), 누운 몸통 모두.
- 형상이 상자·캡슐이 아니면(잘린 사체) 겉모습을 만들지 않는다(예전처럼 한 색으로 그린다).
- 감각 자리의 색: 눈 자리(몸통 앞, 좌우 ±3.2 cm, 땅 위 1.55 m)는 눈 색, 먹는 입(앞, 1.47 m)은 입술 색이고 고개 조각에 있다(고개와 함께 돈다, A144).
  귀는 머리 옆 가장 넓은 쪽(옆, 1.505 m)에 귀 색으로 그린다(소리 받는 점 1.55 m와 달리 그림만, A144). 귀 자리 1.545 m 위 옆은 머리카락이다.
  옷: 윗옷(1.2 m)·띠(0.93 m)·바지(0.6 m)·신(0.25 m)이 가죽옷 색이다.
- 고개 좌우: 마주 선 개체를 보는 눈 영상에서, 그 개체가 고개를 1 rad 돌리면 얼굴 띠(영상 가운데)는 바뀌고(평균 차 > 3)
  윗옷 띠(가운데 아래)는 그대로다(평균 차 < 1). 렌더 자세 = 물리 자세 검사(E)는 어긋남 0.
- 지운 몸체 번호를 다시 쓰는 새 몸체는 겉모습을 물려받지 않는다(A130과 같은 함정)."""
import numpy as np
from origo.w_world.world import World
from origo.w_world.runner import Runner, package, slot
from origo.o_optics import skin
from origo.o_optics.bus import E_BAD, E_CHECKED
from origo.i_interface import body_spec as bs
from origo.m_matter.geometry import cut_convex
from origo.k_mech.agents import CAPSULE


def world():
    w = World(seed=0, threads=2); w.add_agent(0, 0, 0)
    h = w.animals.add('hare', [2.0, 1.0, 0.0]); d = w.animals.add('deer', [2.0, -2.0, 0.0])
    return w, h, d


def surface_error(kind, tris, V):
    """꼭짓점 V가 충돌 형상 겉면에서 떨어진 거리(m)와 해석 겉넓이."""
    P = tris.reshape(-1, 3); lo, hi = P.min(0), P.max(0); c = (lo + hi) / 2
    if kind in ('torso', 'upper', 'fore'):
        ax = int(np.argmax(hi - lo)); o = [i for i in range(3) if i != ax]
        r = float(np.max(np.linalg.norm(P[:, o] - c[o], axis=1))); hl = (hi[ax] - lo[ax]) / 2 - r
        t = np.clip(V[:, ax] - c[ax], -hl, hl); Q = np.tile(c, (len(V), 1)); Q[:, ax] += t
        return np.abs(np.linalg.norm(V - Q, axis=1) - r), 4 * np.pi * r * r + 2 * np.pi * r * 2 * hl
    h = (hi - lo) / 2; d = np.abs(V - c) - h
    return np.abs(np.max(d, axis=1)), 8 * (h[0] * h[1] + h[1] * h[2] + h[0] * h[2])


def area(T): return float(np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1).sum() / 2)


def check_shape(kind, tris):
    parts = skin.parts(kind, tris); assert parts is not None, kind
    T = np.concatenate([p['tris'] for p in parts.values() if p is not None and len(p['tris'])])
    err, A = surface_error(kind, tris, T.reshape(-1, 3))
    N = np.concatenate([p['normals'] for p in parts.values() if p is not None and len(p['tris'])]).mean(1)
    assert (np.einsum('ij,ij->i', np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), N) > 0).all(), kind   # 바깥에서 반시계(뒷면으로 버려지지 않게)
    assert err.max() <= 1e-3, (kind, err.max())
    surf = area(np.concatenate([p['tris'] for k, p in parts.items() if p is not None and k != 'mouth']))
    assert abs(surf - A) <= 0.02 * A, (kind, surf, A)


def test_skin_keeps_collision_shape():
    w, h, d = world(); a = w.agents[0]
    for kind, b in [('torso', a['torso']), ('upper', a['upper'][0]), ('fore', a['fore'][1]), ('hand', a['hand'][0]),
                    ('hare', w.objects[h]['body']), ('deer', w.objects[d]['body'])]:
        check_shape(kind, w.core.triangles(b))
    for p in (bs.torso_capsule(0.4), list(bs.LIE['shape'])):                 # 쪼그린·누운 몸통
        w.core.reshape(a['torso'], CAPSULE, np.asarray(p, np.float32)); check_shape('torso', w.core.triangles(a['torso']))


def test_cut_carcass_has_no_skin():
    w, h, _ = world(); b = w.objects[h]['body']; g = w.geom.get(h); w.ledger.open(('dust', 0))
    V, F = cut_convex(g['V'], g['F'], [1, 0, 0], 0.0); w.geom.edit(h, V, F, w.core, w.ledger, b, ('dust', 0))
    assert skin.parts('hare', w.core.triangles(b)) is None


def color_at(parts, p, names=('body', 'head', 'mouth')):
    """점 p(몸체 좌표)에 가장 가까운 겉모습 삼각형의 색(덮는 차례: 입 > 머리 > 몸). 3 cm 안만 본다(원기둥 칸 높이 5 cm: 처음 1.2 cm는 칸보다 작았다)."""
    best = None
    for n in names:
        q = parts.get(n)
        if q is None or not len(q['tris']): continue
        C = q['tris'].mean(1); i = int(np.argmin(np.linalg.norm(C - p, axis=1)))
        dd = float(np.linalg.norm(C[i] - p))
        if dd < 0.03 and (best is None or n == 'mouth' or dd < best[0] - 1e-3): best = (dd, q['color'][i])
    assert best is not None, p
    return tuple(best[1])


def test_sense_points_and_leather_clothes():
    w, _, _ = world(); t = w.core.triangles(w.agents[0]['torso']); P = skin.parts('torso', t); z0 = bs.TORSO['z']
    def front(h, y=0.0):
        z = h - z0; hl = bs.TORSO['half_len']; r = bs.TORSO['radius']
        rho = r if abs(z) <= hl else np.sqrt(max(r * r - (abs(z) - hl) ** 2, 0.0)); return np.array([np.sqrt(max(rho * rho - y * y, 0.0)), y, z])
    def side(h, s):
        z = h - z0; rho = np.sqrt(bs.TORSO['radius'] ** 2 - (z - bs.TORSO['half_len']) ** 2); return np.array([0.0, s * rho, z])
    for y in (0.032, -0.032): assert color_at(P, front(bs.EYE_Z, y)) == skin.EYE
    assert P['mouth'] is None and color_at(P, front(1.466), ('head',)) == skin.LIP
    for s in (1, -1): assert color_at(P, side(1.505, s)) in skin.EAR_COLORS and color_at(P, side(1.56, s)) == skin.HAIR
    L = skin.HIDE
    assert color_at(P, front(1.2, 0.05)) == L['top'] and color_at(P, front(0.93, 0.05)) == L['belt']
    assert color_at(P, front(0.6, 0.05)) == L['bottom'] and color_at(P, front(0.25, 0.05)) == L['shoe']


def test_face_turns_with_head_shirt_does_not():
    w = World(seed=0, threads=2); w.add_agent(0, 0, 0); w.add_agent(1.2, 0, np.pi)          # 둘이 1.2 m 떨어져 마주 본다
    for _ in range(80): w.control_tick()
    r = Runner(w, render=True, sound=False, b_procs=False, fake=None, e_every=1)
    def frame():
        for _ in range(8): r.control_tick()
        r.run(0.0); return r.bus.latest(0).astype(float)                                     # 개체 0의 눈
    try:
        a = frame(); w.gaze_yaw[1] = 1.0; b = frame()
        n = a.shape[0]; c = n // 2; cols = slice(c - n // 9, c + n // 9)
        face = np.abs(a[c - n // 16:c + n // 16, cols] - b[c - n // 16:c + n // 16, cols]).mean()
        lo = c + int(n * 0.20); shirt = np.abs(a[lo:lo + n // 8, cols] - b[lo:lo + n // 8, cols]).mean()
        assert face > 3 and shirt < 1, (face, shirt)
        assert r.bus.ctr[E_CHECKED] >= 2 and r.bus.ctr[E_BAD] == 0
    finally:
        r.close()


def test_reused_slot_does_not_inherit_skin():
    from origo.o_optics.scene import RenderScene
    w, h, _ = world(); pkg = package(w); s = int(slot(w.agents[0]['torso']))
    assert pkg['skins'][s] == 'torso/0' and pkg['skins'][int(slot(w.objects[h]['body']))] == 'hare'
    rs = RenderScene(pkg, max(pkg['meshes']) + 1)
    assert s in rs.head
    box = w.core.triangles(w.objects[h]['body'])
    rs.apply(('remove', s)); rs.apply(('mesh', s, 99, box, (0.5, 0.5, 0.5)))
    assert s not in rs.skins and s not in rs.head


def test_leopard_look():
    """표범(A141) 겉모습: 충돌 상자 그대로(위 모양 기준과 같음), 렌더 칸 종류가 'leopard'다. 앞면 눈 자리(앞, 좌우 ±4 cm, 위로 6 cm)는 눈 색,
    배 가운데는 배 색, 옆면은 바탕 털과 검은 무늬 둘 다 있고 무늬가 옆면의 15~45%다(점박이)."""
    from origo.w_world.runner import skin_kinds
    w = World(seed=0, threads=2); o = w.animals.add('leopard', [0.0, 0.0, 0.0]); b = w.objects[o]['body']
    assert skin_kinds(w)[int(slot(b))] == 'leopard'
    T = w.core.triangles(b); check_shape('leopard', T)
    P = skin.parts('leopard', T)['body']; c = (T.reshape(-1, 3).min(0) + T.reshape(-1, 3).max(0)) / 2; a, bb, cc = skin.SPECIES['leopard']['half']
    for s in (1, -1): assert color_at({'body': P}, c + [a, s * 0.04, 0.06]) == skin.EYE
    assert color_at({'body': P}, c + [0.0, 0.0, -cc]) == skin.LEOPARD['belly']
    C = P['tris'].mean(1) - c; side = np.abs(np.abs(C[:, 1]) - bb) < 1e-4
    cols = [tuple(x) for x in P['color'][side]]; f = np.mean([x == skin.LEOPARD['spot'] for x in cols])
    assert skin.LEOPARD['fur'] in cols and 0.15 <= f <= 0.45, f
