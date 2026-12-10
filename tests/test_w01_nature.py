"""자연 채우기와 세계 보기(A96·A97). 기준은 돌리기 전에 적었다(재현 비트 동일, 장부 A):
- `World(nature=True)`는 원점 청크에 나무(줄기·수관, 움직이지 않음)·죽은 가지·송진·돌·큰 바위를 둔다. 나무 ≥ 20, 돌 ≥ 100.
  야영지(반경 15 m) 안에는 자연물이 없다. 만든 뒤 깨어 있는 몸체는 산 동물뿐이다(동물은 늘 깨어 있다, A98). 같은 시드 두 세계는 상태 해시가 같고, 다른 시드는 다르다.
- 상세 창을 옆 청크로 옮기면 그 청크가 채워지고, 돌아오면 원점 청크는 다시 채우지 않고 얼렸던 것을 되살린다(물체 수 그대로).
- 저장 → 복원 → 계속이 비트 동일하다(자연 상태 포함). 장부 닫힘.
- 지도: 64 px × 8 = 512 × 512 RGB, 상세 창 칸 테두리가 노랑이다.
- 자유 시점: w를 1초 누르면 3 m, Shift와 함께면 15 m 간다. 왼쪽 화살표 1초 = 60°.
- 개체 없는 세계에서 자유 시점이 다른 청크로 가면 상세 창이 그 청크로 옮겨 간다(Runner.follow_camera)."""
import numpy as np
from origo.w_world.world import World
from origo.w_world.runner import Runner


def test_nature_fills_origin_chunk_deterministically():
    a, b, c = World(seed=0, threads=2, nature=True), World(seed=0, threads=2, nature=True), World(seed=1, threads=2, nature=True)
    n = a.nature.counts[(0, 0)]; assert n['tree'] >= 20 and n['stone'] >= 100, n
    assert a.state_hash() == b.state_hash() and a.state_hash() != c.state_hash()
    assert not [x for x in a.core.active_ids() if x in a.body_obj and x not in a.animal_bodies()]
    X = a.core.poses64(np.array([o['body'] for k, o in a.objects.items() if k not in a.animals.a], np.uint32))[:, :2]   # 동물은 돌아다닌다
    assert np.hypot(X[:, 0], X[:, 1]).min() > 15.0
    a.ledger.check_closed()


def test_nature_new_chunk_and_return():
    w = World(seed=0, threads=2, nature=True); n0 = len(w.objects)
    w.move_detail((1, 0)); assert (1, 0) in w.nature.counts and len(w.objects) > n0
    n1 = len(w.objects)
    for _ in range(300): w.control_tick()                                  # 새로 둔 물체가 잠들 때까지
    w.move_detail((0, 0)); assert len(w.objects) == n1
    alive = sum(o['body'] is not None for o in w.objects.values()); assert alive >= n0 - 5, (alive, n0)
    w.ledger.check_closed(); w.water.check(); w.chunks.check()
    blob = w.save()
    for _ in range(50): w.control_tick()
    h = w.state_hash(); w2 = World.restore(blob, 2)
    for _ in range(50): w2.control_tick()
    assert w2.state_hash() == h and w2.nature.done == w.nature.done


def test_world_map_image():
    w = World(seed=0, threads=2); img = w.chunks.map_rgb(detail=[w.detail_chunk], cam=(0, 1))
    assert img.shape == (512, 512, 3) and img.dtype == np.uint8
    r = (64 - (0 + 32) - 1) * 8 + 7; c = (0 + 32) * 8                      # 원점 청크 아래 테두리(위 = 북)
    assert tuple(img[r, c + 3]) == (255, 216, 25), tuple(img[r, c + 3])


def test_free_camera_held_keys():
    from origo.i_interface.observer import fly_held
    s = [0.0, 0.0, 2.0, 0.0, 0.0]
    for _ in range(30): s = fly_held(s, {'w'}, 1 / 30)
    assert abs(s[0] - 3.0) < 1e-9
    s = [0.0, 0.0, 2.0, 0.0, 0.0]
    for _ in range(30): s = fly_held(s, {'w', 'Shift'}, 1 / 30)
    assert abs(s[0] - 15.0) < 1e-9
    s = [0.0, 0.0, 2.0, 0.0, 0.0]
    for _ in range(30): s = fly_held(s, {'ArrowLeft'}, 1 / 30)
    assert abs(s[3] - np.radians(60)) < 1e-9


def test_window_follows_free_camera():
    w = World(seed=0, threads=2, nature=True)
    r = Runner(w, render=False, sound=False, b_procs=False, fake=None)
    try:
        r.cam_chunk = (0, 1); r.follow_camera()
        assert r.w.detail_chunk == (0, 1) and (0, 1) in r.w.nature.counts
    finally:
        r.close()


def test_streams_carve_channels_and_flow():
    """물길: 같은 시드 → 같은 물길. 물길 청크 (0, 1)의 창 높이가 이웃 창과 경계에서 같고(A75), 물길 가운데가 둑(1.5 hw 밖)보다 낮다.
    창에 샘이 생기고 60초 뒤 젖은 칸이 30칸 넘는다. 장부·물 닫힘."""
    from origo.w_world.nature import stream_segments
    from origo.w_world import terrain
    a, b = stream_segments(0), stream_segments(0); assert len(a) == len(b) > 50 and all(np.array_equal(x['P'], y['P']) for x, y in zip(a, b))
    _, H1 = terrain.generate(0, center=(0.0, 128.0), streams=a); _, H2 = terrain.generate(0, center=(128.0, 128.0), streams=a)
    assert np.array_equal(H1[:, -1], H2[:, 0])
    s = next(x for x in a if np.abs(x['P'] - [0.0, 128.0]).max(1).min() < 1.0)
    xs = np.linspace(-64, 64, 257); p = s['P'][len(s['P']) // 4]
    if np.abs(p - [0.0, 128.0]).max() < 63:
        i, j = int(round((p[0] + 64) / 0.5)), int(round((p[1] - 128.0 + 64) / 0.5)); assert H1[j, i] < H1[j, max(i - 12, 0)] - 0.2 or H1[j, i] < H1[j, min(i + 12, 256)] - 0.2
    w = World(seed=0, threads=2, nature=True); w.move_detail((0, 1)); assert w.water.springs
    for _ in range(6000): w.control_tick()
    assert (w.water.surf.h > 1e-3).sum() > 30
    w.ledger.check_closed(); w.water.check()


def test_mountains_lakes_animals_and_clay():
    """산맥·호수·동물·강가 점토(A98). 기준은 돌리기 전에 적었다:
    - 자연 세계의 큰 규모 높이는 원점 2 km 안이 실험 세계와 같고(산맥이 0), 최고 500 m 넘는 산이 있다. 실험 세계 높이는 그대로다(최고 100 m 밑).
    - 호수 청크로 창을 옮기면 물이 차고(> 0) 그 물이 창 가장자리 칸에 닿지 않는다.
    - 창을 열어 간 청크 가운데 사슴이 있는 청크가 있고, 물길이 지나는 청크에는 강가 점토가 있다.
    - 창을 옮기면 창 밖 산 동물은 얼고, 돌아오면 같은 수가 살아서 되살아난다(시점 따라가기처럼 창 밖 깨어 있는 물체도 얼린다). 장부·물 닫힘."""
    from origo.w_world.chunks import elevation, SIZE, HALF
    from origo.w_world.nature import lake_chunks
    z1, z0 = elevation(0, True), elevation(0); c = (np.arange(64) - HALF) * SIZE; X, Y = np.meshgrid(c, c)
    near = np.hypot(X, Y) < 2000; assert np.array_equal(z1[near], z0[near]) and z1.max() > 500 and z0.max() < 100
    w = World(seed=0, threads=2, nature=True); alive0 = sum(st['alive'] for st in w.animals.a.values())
    L = lake_chunks(0); lake = min(L, key=lambda ij: abs(ij[0]) + abs(ij[1]))
    w.move_detail(lake, freeze_awake=True); s = w.water.surf; assert s.mass() > 0 and not (s.h[0].any() or s.h[-1].any() or s.h[:, 0].any() or s.h[:, -1].any())
    assert sum(1 for o, st in w.animals.a.items() if w.objects[o]['body'] is None) >= alive0
    seen = {}
    for c in [(0, 1), (1, 1), (-1, 0), (1, 0), (0, -1), (2, 1), (-1, 1), (1, -1)]:
        for _ in range(400): w.control_tick()
        w.move_detail(c, freeze_awake=True); seen[c] = w.nature.counts[c]
    assert any(n['deer'] > 0 for n in seen.values()), seen
    assert any(n['clay'] > 0 for n in seen.values()), seen
    for _ in range(400): w.control_tick()
    w.move_detail((0, 0), freeze_awake=True); assert sum(1 for o, st in w.animals.a.items() if st['alive'] and w.objects[o]['body'] is not None) >= alive0
    w.ledger.check_closed(); w.water.check()


def test_live_animals_do_not_dig_and_digging_sends_only_terrain():
    """A99: 산 동물의 미끄러지는 몸(다리 대신)은 땅을 파지 않고 마찰열을 내지 않는다(사슴이 있는 청크 20초: 판 부피 0, 땅 마찰열 0).
    지형을 고치면(파기) 관찰자에 전체 장면 대신 지형만 보낸다(전체 장면은 관찰자를 약 2초 멈췄다)."""
    w = World(seed=0, threads=2, nature=True, detail_chunk=(1, 0))
    if not any(st['sp'] == 'deer' for st in w.animals.a.values()): w.animals.add('deer', [140.0, 20.0, w.ground(140.0, 20.0)])   # 시험이 사슴을 둔다(자연 채우기의 난수에 기대지 않게)
    for _ in range(2000): w.control_tick()
    assert w.dig.dug == 0.0
    assert all(w.heat.bodies[o].mean_T() < 300.0 for o in w.animals.a if o in w.heat.bodies)
    class Conn:
        def __init__(self): self.m = []
        def send(self, m): self.m.append(m)
        def poll(self): return False
    r = Runner(w, render=False, sound=False, b_procs=False, fake=None)
    try:
        c = Conn(); r.oconn = c
        n = w.H.shape[0]; req = np.asarray(w.core.spec(w.terrain_body)['p'][2:2 + n * n], np.float32).reshape(n, n)
        w.edit_terrain(w.terrain_body, 10, 10, req[10:12, 10:12] - 0.01); r.mesh_changed()
        kinds = [m[0] for m in c.m]; assert 'terrain' in kinds and 'reset' not in kinds and not getattr(w, 'scene_reset', False)
    finally:
        r.oconn = None; r.close()


def sapling(w, x, y, r=0.025, H=2.0):
    """평지에 어린나무 하나(자연 채우기와 같은 꼴): 줄기 8각 기둥 + 수관, 뿌리 이음."""
    ang = np.linspace(0, 2 * np.pi, 9)[:8]; ring = np.stack([r * np.cos(ang), r * np.sin(ang)], 1)
    g = max(w.ground(x + a, y + b) for a, b in ring) + 0.002
    lean = np.array([np.tan(np.radians(3.0)) * H, 0.0])                       # 3° 기운 나무(자연 채우기는 1~4°)
    tr = w.add_object('wood', 'hull', np.concatenate([np.c_[ring, np.zeros(8)], np.c_[ring * 0.7 + lean, np.full(8, H)]]), [x, y, g], grain=[0, 0, 1])
    u = np.random.default_rng(0).normal(size=(24, 3)); u /= np.linalg.norm(u, axis=1, keepdims=True)
    cr = w.add_object('foliage', 'hull', u * [0.4, 0.4, 0.4], [x + lean[0], y, g + H]); w.nature.root(tr, cr, np.array([x, y, g]), r)
    return tr, cr, g


def top_z(w, o): return float(w.mesh_world(o)[0][:, 2].max())


def test_trees_stand_fall_when_cut_and_break_when_bent():
    """A100: 줄기는 움직이는 나무 몸체이고 뿌리 이음으로 서 있다. 기준은 돌리기 전에 적었다:
    - 어린나무(지름 5 cm, 2 m, 3° 기욺)가 5초 동안 1 mm 넘게 기울지 않는다.
    - 땅 위 0.3 m에서 잘리면(자르기 모형이 나누는 것과 같은 평면 나누기) 밑동은 그대로(1 cm 안), 윗부분과 수관은 3초 안에 0.5 m 넘게 쓰러진다.
    - 수관 높이에서 옆으로 미는 힘의 토크가 뿌리 상한(휨 강도 × π r³/4)의 1.3배면 뿌리가 꺾이고, 0.5배면 서 있다.
    - 저장 → 복원 → 계속이 비트 동일(뿌리 이음 포함). 장부 닫힘."""
    w = World(seed=0, threads=2)
    a, ca, ga = sapling(w, 20.0, 5.0); b, cb, gb = sapling(w, 24.0, 5.0); c, cc, gc = sapling(w, 28.0, 5.0)
    z = {o: top_z(w, o) for o in (a, b, c)}
    for _ in range(500): w.control_tick()
    assert all(abs(top_z(w, o) - z[o]) < 1e-3 for o in (a, b, c))
    blob = w.save()
    for _ in range(50): w.control_tick()
    h = w.state_hash(); w2 = World.restore(blob, 2)
    for _ in range(50): w2.control_tick()
    assert w2.state_hash() == h
    pieces = w.split_object(a, np.array([0, 0, 1.0]), ga + 0.3, gap=0.003); assert len(pieces) == 2
    stump = next(o for o in pieces if w.mesh_world(o)[0][:, 2].min() < ga + 0.05); top = next(o for o in pieces if o != stump)
    zs = top_z(w, stump); zc = top_z(w, ca)
    for _ in range(300): w.control_tick()
    assert abs(top_z(w, stump) - zs) < 0.01 and zc - top_z(w, ca) > 0.5, (top_z(w, stump), zs, zc, top_z(w, ca))
    T = w.nature.roots[b]['T']; H = 2.0
    for o, k in ((c, 0.5), (b, 1.3)):                                       # 약한 쪽 먼저, 뿌리가 꺾이면 밀기를 멈춘다(쓰러진 나무가 이웃을 치지 않게)
        cb_ = w.nature.roots[o]['crown']; body = w.objects[cb_]['body']
        for _ in range(50):
            X = w.core.poses64(np.array([body], np.uint32))[0]; w.core.push(body, np.array([k * T / H, 0, 0], np.float32), X[:3]); w.control_tick()
            if w.nature.roots[o]['con'] is None: break
    assert w.nature.roots[b]['con'] is None and w.nature.roots[c]['con'] is not None, w.nature.log
    w.ledger.check_closed()


def test_boulders_are_heavy_movable_rocks():
    """A100: 큰 바위는 잠든 무거운 물체다(움직이지 않는 몸체가 아니다: 깨짐·불·자르기 모형이 다룬다). 세게 밀면 움직인다."""
    w = World(seed=0, threads=2, nature=True)
    bo = [o for o, r in w.objects.items() if r['material'] == 'granite' and not r.get('static') and w.ledger[('object', o)] > 50.0]
    assert len(bo) >= 3 and not any(w.core.is_active(w.objects[o]['body']) for o in bo)
    o = bo[0]; b = w.objects[o]['body']; m = w.ledger[('object', o)]; x0 = w.core.poses64(np.array([b], np.uint32))[0][:3].copy()
    for _ in range(100):
        X = w.core.poses64(np.array([b], np.uint32))[0]; w.core.push(b, np.array([2.0 * m * 9.81, 0, 0], np.float32), X[:3]); w.control_tick()
    assert np.linalg.norm(w.core.poses64(np.array([b], np.uint32))[0][:3] - x0) > 0.05


def swing(w, tr, x, y, z, side, n, v=10.0, seed=0):
    """1 kg 부싯돌 쐐기(날 수평, 줄기 접선 방향)를 줄기 옆 side 쪽에서 v m/s로 n번까지 던진다(높이 ±2 cm 흩어짐). 줄기가 끊기면 멈춘다. 반환: (친 횟수, 도끼)."""
    from origo.experiments.exp02 import axe_pts
    c = np.sqrt(0.5); q = np.array((c, 0, -c, 0) if side < 0 else (c, 0, c, 0), np.float32); rng = np.random.default_rng(seed)
    ax = w.add_object('flint', 'hull', axe_pts(H=0.15, T=0.07), [x, y, z + 3], q=q, sleep_allowed=False); n0 = len(w.nature.roots)
    for i in range(n):
        b = w.objects[ax]['body']
        w.core.set_pose(b, np.array([x + side * 0.17, y, z + rng.uniform(-0.02, 0.02)]), q)
        w.core.set_velocity(b, np.array([-side * v, 0, 0], np.float32), np.zeros(3, np.float32))
        for _ in range(20): w.control_tick()
        if len(w.nature.roots) > n0: return i + 1, ax
    return n, ax


def test_stone_axe_fells_tree_by_chopping():
    """A101 찍기. 기준은 돌리기 전에 적었다:
    - 1 kg 돌도끼 10 m/s(약 48 J) 수평 타격을 지름 10 cm 줄기 땅 위 1 m에 기운 쪽에서 하면 40~200번 안에 끊긴다
      (찍기 에너지 0.5 MJ/m² × 단면 약 64 cm² / 48 J ≈ 70번 예측). 끊기면 V 홈 부스러기가 분진으로 가고 윗부분은 3초 안에 0.5 m 넘게 쓰러진다.
      밑동은 뿌리가 남는다. 도끼는 한 조각, 질량 그대로다(나무는 돌을 깨뜨릴 만큼 누르지 못한다).
    - 지름 20 cm 줄기를 반대쪽(등 쪽)에서 찍으면 130~520번(예측 약 260번)에 끊기고, 윗부분은 그루터기 등 쪽 반에 얹혀 3초 동안 서 있다(10 cm 안:
      질량 중심이 기욺 3°로 약 8 cm 비켜도 반지름 9 cm 안). 수관을 옆으로 20 N으로 밀면 쓰러진다.
    - 장부 닫힘."""
    w = World(seed=0, threads=2)
    a, ca, ga = sapling(w, 20.0, 5.0, r=0.05, H=4.0); b, cb, gb = sapling(w, 26.0, 5.0, r=0.1, H=4.0)
    for _ in range(50): w.control_tick()
    m_ax = None
    for tr, cr, g, side, x, lo, hi in ((a, ca, ga, 1, 20.0, 40, 200), (b, cb, gb, -1, 26.0, 130, 520)):
        zc = top_z(w, cr); n, ax = swing(w, tr, x, 5.0, g + 1.0, side, hi + 1)
        assert lo <= n <= hi, n
        assert sum(1 for o in w.objects.values() if o['material'] == 'flint' and o['body'] is not None) == 1 and abs(w.ledger[('object', ax)] - 0.9555) < 1e-3
        w.remove_object(ax, w.dust('flint'))
        for _ in range(300): w.control_tick()
        stump = next(o for o, r in w.nature.roots.items() if r['con'] is not None and abs(w.body_frame(o)[1][0] - x) < 0.3 and w.mesh_world(o)[0][:, 2].max() < g + 1.3)
        if side > 0: assert zc - top_z(w, cr) > 0.5 and top_z(w, stump) < g + 1.2, (zc, top_z(w, cr))
        else:
            assert abs(zc - top_z(w, cr)) < 0.1, (zc, top_z(w, cr))
            body = w.objects[cr]['body']
            for _ in range(200):
                X = w.core.poses64(np.array([body], np.uint32))[0]; w.core.push(body, np.array([20.0, 0, 0], np.float32), X[:3]); w.control_tick()
            assert zc - top_z(w, cr) > 0.5, (zc, top_z(w, cr))
    w.ledger.check_closed()


def test_branches_break_off_and_follow_the_cut():
    """A101 산 가지. 기준은 돌리기 전에 적었다:
    - 자연 세계 원점 청크의 큰 나무에 가지 ≥ 50개, 만든 뒤 잠들어 있다(자연 첫 시험과 같이 깨어 있는 몸체는 동물뿐).
    - 가지 끝을 아래로 미는 힘의 토크가 이음 상한(휨 강도 × π r³/4)의 1.3배면 꺾여 떨어지고(기록 'branch_off', 1초 뒤 붙은 점보다 0.3 m 넘게 아래),
      0.5배면 붙어 있다(끝이 2 cm 안).
    - 가지 아래에서 줄기를 끊으면 가지는 윗조각이 갖고, 윗조각을 밀어 쓰러뜨리면 붙은 채 따라 내려간다(0.5 m 넘게). 장부 닫힘."""
    w = World(seed=0, threads=2, nature=True)
    assert w.nature.counts[(0, 0)]['branch'] >= 50
    assert not [x for x in w.core.active_ids() if x in w.body_obj and x not in w.animal_bodies()]
    v = World(seed=0, threads=2); trs = []
    for x in (20.0, 24.0, 28.0):
        tr, cr, g = sapling(v, x, 5.0, r=0.12, H=5.0)
        for s in range(50):
            lean = np.array([np.tan(np.radians(3.0)) * 5.0, 0.0])
            if v.nature.branches([dict(tr=tr, base=np.array([x, 5.0, g]), lean=lean, Ht=5.0, r=0.12, c=np.array([x + lean[0], 5.0, g + 5.0]), Rc=0.4, hc=0.4)], np.random.default_rng(s)): break
        trs.append(tr)
    for _ in range(50): v.control_tick()
    def tip(p):
        V = v.mesh_world(p['obj'])[0]; R, x = v.body_frame(p['obj']); d = R @ v.objects[p['obj']]['grain']; e = V @ d; return V[e > e.max() - 1e-3].mean(0)   # 끝 고리 가운데
    for tr, k in ((trs[0], 0.5), (trs[1], 1.3)):
        p = v.nature.roots[tr]['parts'][0]; R, x = v.body_frame(tr); at = R @ p['local'] + x; t0 = tip(p); b = v.objects[p['obj']]['body']
        F = k * p['T'] / max(np.hypot(*(t0 - at)[:2]), 0.1)
        for _ in range(60):
            v.core.push(b, np.array([0, 0, -F], np.float32), tip(p)); v.control_tick()
            if p not in v.nature.roots[tr]['parts']: break
        for _ in range(100): v.control_tick()
        if k < 1: assert p in v.nature.roots[tr]['parts'] and np.linalg.norm(tip(p) - t0) < 0.02, (tip(p), t0)
        else: assert any(l[1] == 'branch_off' and l[3] == p['obj'] for l in v.nature.log) and v.mesh_world(p['obj'])[0][:, 2].max() < at[2] - 0.3
    tr = trs[2]; p = v.nature.roots[tr]['parts'][0]; R, x = v.body_frame(tr); at = R @ p['local'] + x
    pieces = v.split_object(tr, np.array([0, 0, 1.0]), at[2] - 0.5, gap=0.003)
    top = next(o for o in pieces if v.mesh_world(o)[0][:, 2].min() > at[2] - 0.6)
    assert p['obj'] in [q['obj'] for q in v.nature.roots[top]['parts']]
    cb = v.objects[v.nature.roots[top]['crown']]['body']                    # 평평하게 자른 굵은 줄기는 그루터기에 얹혀 선다: 수관을 밀어 쓰러뜨린다
    for _ in range(300):
        X = v.core.poses64(np.array([cb], np.uint32))[0]; v.core.push(cb, np.array([200.0, 0, 0], np.float32), X[:3]); v.control_tick()
    assert p['obj'] in [q['obj'] for q in v.nature.roots[top]['parts']]       # 가지는 쓰러진 윗조각에 붙은 채
    assert v.mesh_world(p['obj'])[0][:, 2].max() < at[2] - 0.5
    w.ledger.check_closed(); v.ledger.check_closed()
