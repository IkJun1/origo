"""EXP01 석기(REQUIREMENTS 4절)와 그 요구 K03·S02·S03·S04·M03. 기준은 돌리기 전에 적었다(ACCURACY_TARGET, REQUIREMENTS 3절):
- S02: 하중 미달은 무손상, 초과는 분리. 타격 조건(속도·위치)을 바꾸면 조각 부피가 10% 넘게 또는 절단면이 5° 넘게 다르다.
- M03: 조각과 분진의 질량 합 A 등급(상대 1e-9). 조각은 부모의 속도를 잇는다. D9(2 cm) 미만은 분진.
- D: 분리 뒤 0.5초 동안 NaN 0, 역학 에너지 증가 ≤ 0.1%/s(+ 1 mJ 반올림).
- S03: 깨짐·절단 뒤 저장 → 복원 → 계속 실행이 비트 동일(A).
- S04: 날이 예리할수록 자르는 데 드는 힘이 작다(단조). 무딘 면은 같은 힘·일로 자르지 못한다.
- K03: 10 m/s 2 cm 구가 2 cm 판을 통과하지 않는다. 5단 쌓기가 20초 동안 서 있다(정지 이동 ≤ 1e-5 m/s, 정지 관통 ≤ 1 mm).
- EXP01: 스크립트 제어기(B 명령만)가 돌을 쳐서 날 있는 조각(D9 이상, 쐐기각 ≤ 40°)을 만들고, 그 조각으로 나무 널을 둘로 자른다."""
import numpy as np
import pytest
from origo.w_world.world import World, D9
from origo.experiments import exp01
from origo.experiments.common import prism, cobble
from origo.s_solids.section import max_dim, edges
from origo.s_solids.cutting import tool_contact, Cutting
from origo.m_matter import materials

G = 9.81


def mech_energy(w):
    E = 0.0
    for k, o in w.objects.items():
        if o['body'] is None or o.get('static'): continue
        X = w.core.poses64(np.array([o['body']], np.uint32))[0]; m = w.ledger[('object', k)]
        I = np.array(w.core.spec(o['body'])['inertia']).reshape(3, 3)
        from origo.o_optics.scene import quat_mat
        R = quat_mat(X[None, 3:7])[0]; com = w.mesh_world(k)[0].mean(0) if 'V' in w.geom.get(k) else X[:3]
        E += 0.5 * m * X[7:10] @ X[7:10] + 0.5 * X[10:13] @ (R @ I @ R.T) @ X[10:13] + m * G * com[2]
    return E


def drop(v, inset, along=0.0, seed=3):
    """작업대(정적) 위 부싯돌 몸돌의 +x 모서리 안쪽 inset을 화강암 망치돌(자유 물체, 약 0.8 kg)이 속도 v로 내리친다."""
    w = World(seed=0, threads=2); rng = np.random.default_rng(seed)
    w.add_object('wood', 'box', [0.3, 0.3, 0.4], [0, 0, 0.4], static=True)
    core = w.add_object('flint', 'hull', prism((0.05, 0.04), (0.09, 0.07), 0.045, rng, 0.002), [0, 0, 0.801])
    for _ in range(30): w.control_tick(np.zeros((0, 31), np.float32))
    V, _ = w.mesh_world(core); p = np.array([V[:, 0].max() - inset, along, V[:, 2].max()])
    ham = w.add_object('granite', 'hull', cobble(np.random.default_rng(11), 0.05, n=300), p + [0, 0, 0.05])
    w.core.set_velocity(w.objects[ham]['body'], np.array([0, 0, -v], np.float32), np.zeros(3, np.float32))
    total0 = w.ledger.total(); m_core0 = w.ledger[('object', core)]
    for _ in range(20):
        w.control_tick(np.zeros((0, 31), np.float32))
        if w.fracture.log: break
    return w, core, ham, total0, m_core0


@pytest.mark.parametrize('v', [0.5, 1.5])
def test_s02_below_threshold_no_damage(v):
    w, core, ham, total0, m0 = drop(v, 0.008)
    for _ in range(30): w.control_tick(np.zeros((0, 31), np.float32))
    assert not w.fracture.log and len(w.objects) == 3 and w.ledger[('object', core)] == m0 and w.geom.get(core)['rev'] == 0


def flake_of(w, core):
    out = w.fracture.log[0][5]; fl = [o for o in out if o != core]
    return fl, w.fracture.log[0]


def test_s02_m03_split_mass_energy():
    w, core, ham, total0, m0 = drop(6.0, 0.008)
    assert w.fracture.log, 'no fracture at 6 m/s'
    fl, entry = flake_of(w, core)
    assert entry[1] == core and fl, 'the core (not the hammer) breaks and a flake object appears'
    dust = w.ledger[('dust', 'flint')] if ('dust', 'flint') in w.ledger.index else 0.0
    parts = sum(w.ledger[('object', o)] for o in [core, *fl]) + dust
    assert abs(parts - m0) <= 1e-9 * m0                                     # M03: 조각 + 분진 = 원래(A)
    assert abs(w.ledger.total() - total0) <= 1e-9 * total0; w.ledger.check_closed()
    for o in fl:
        assert max_dim(w.geom.get(o)['V']) >= D9                              # D9 이상만 물체
        X = w.core.poses64(np.array([w.objects[o]['body']], np.uint32))[0]; assert np.isfinite(X).all()
    E0 = mech_energy(w)
    for i in range(50):
        w.control_tick(np.zeros((0, 31), np.float32)); w.check_state()
        assert mech_energy(w) <= E0 * (1 + 0.001 * (i + 1) * 0.01) + 1e-3      # D: 근거 없는 에너지 증가 없음


def test_s02_conditions_change_shape():
    """속도와 맞은 점을 바꾸면 조각 모양이 바뀐다(부피 10% 넘게 또는 절단면 5° 넘게)."""
    shapes = []
    for v, inset, along in ((6.0, 0.008, 0.0), (9.0, 0.008, 0.0), (6.0, 0.014, 0.015)):
        w, core, *_ = drop(v, inset, along)
        fl, entry = flake_of(w, core); assert fl
        f = max(fl, key=lambda o: w.ledger[('object', o)]); V = w.geom.get(f)['V']
        X = V - V.mean(0); n = np.linalg.eigh(X.T @ X)[1][:, 0]
        shapes.append((w.ledger[('object', f)] / materials.get('flint')['density'], n))
    for i in range(3):
        for j in range(i + 1, 3):
            (va, na), (vb, nb) = shapes[i], shapes[j]
            ang = np.degrees(np.arccos(min(1.0, abs(na @ nb))))
            assert abs(va - vb) > 0.1 * max(va, vb) or ang > 5, (i, j, va, vb, ang)


def test_m03_small_piece_becomes_dust():
    w = World(seed=0, threads=2)
    o = w.add_object('flint', 'box', [0.05, 0.05, 0.05], [0, 0, 0.06]); m0 = w.ledger[('object', o)]
    X = w.core.poses64(np.array([w.objects[o]['body']], np.uint32))[0]
    w.core.set_velocity(w.objects[o]['body'], np.array([0.3, 0, 0], np.float32), np.array([0, 0, 1.0], np.float32))
    out = w.split_object(o, np.array([1, 1, 1]) / np.sqrt(3), (np.array([0.05, 0.05, 0.11]) - [0.004] * 3) @ (np.ones(3) / np.sqrt(3)))
    assert out == [o]                                                         # 모서리 1 cm 조각은 D9 미만: 분진
    assert abs(w.ledger[('object', o)] + w.ledger[('dust', 'flint')] - m0) <= 1e-12 * m0
    out = w.split_object(o, np.array([1.0, 0, 0]), 0.0)
    assert len(out) == 2
    v = [w.core.poses64(np.array([w.objects[k]['body']], np.uint32))[0][7:13] for k in out]
    assert all(np.allclose(x[3:], [0, 0, 1.0], atol=1e-6) for x in v)       # 각속도를 잇는다
    assert abs(sum(w.ledger[('object', k)] for k in out) + w.ledger[('dust', 'flint')] - m0) <= 1e-12 * m0


def test_s03_restore_after_fracture_bitwise():
    w, core, *_ = drop(6.0, 0.008); assert w.fracture.log
    for _ in range(3): w.control_tick(np.zeros((0, 31), np.float32))
    blob = w.save()
    for _ in range(60): w.control_tick(np.zeros((0, 31), np.float32))
    w2 = World.restore(blob, threads=2)
    for _ in range(60): w2.control_tick(np.zeros((0, 31), np.float32))
    assert w2.state_hash() == w.state_hash()


def wedge(angle_deg, L=0.04, h=0.02):
    """날 길이 L, 높이 h, 쐐기각 angle의 볼록 쐐기(날은 아래 z = 0, x축 방향)."""
    t = h * np.tan(np.radians(angle_deg) / 2)
    P = np.array([[x, y, z] for x in (-L / 2, L / 2) for (y, z) in ((0, 0), (-t, h), (t, h))])
    from origo.m_matter.geometry import hull_mesh
    m = hull_mesh(P); return m.vertices, edges(m.faces)


def test_s04_sharper_needs_less_force():
    sigma = materials.get('wood')['cut_strength']
    F = [sigma * tool_contact(*wedge(a), np.array([0, 0, -1.0]))[0] for a in (15, 30, 60, 90, 150)]
    assert all(a < b for a, b in zip(F, F[1:])), F                            # 단조


def test_s04_blunt_rubs_sharp_cuts():
    """같은 힘(40 N)·같은 마찰 일로 문지를 때 예리한 쐐기(20°)는 널을 자르고, 무딘 면(상자 밑면)은 깎지 못한다."""
    res = {}
    for name in ('sharp', 'blunt'):
        w = World(seed=0, threads=2)
        board = w.add_object('wood', 'hull', prism((0.04, 0.10), (0.04, 0.10), 0.006), [0, 0, 0.0005])
        if name == 'sharp':
            V, _ = wedge(20, L=0.03); tool = w.add_object('flint', 'hull', V, [0, 0, 0.0065])
        else:
            tool = w.add_object('flint', 'box', [0.015, 0.01, 0.01], [0, 0, 0.0165])
        a, b = w.objects[tool]['body'], w.objects[board]['body']
        cut = Cutting(w); steps = 5
        for i in range(400):                                                  # 합성한 쌍 요약: 법선 −z, 미끄럼 x축, 40 N, 미끄럼 1 mm/틱
            S = np.zeros(6); S[0] = (0.1 ** 2) * 0.01
            row = np.array([[a, b, 40.0 * steps * 0.002, 0.5 * 40.0 * 0.001, 0.001, 0, 0, 0.0065, 0, 0, -1.0, steps, *S]])
            cut.consume(row, 0.002)
        res[name] = len([o for o, v in w.objects.items() if v['material'] == 'wood' and v['body'] is not None])
    assert res['sharp'] == 2 and res['blunt'] == 1, res


def test_k03_no_tunnel_and_stack():
    w = World(seed=0, threads=2)
    w.add_object('wood', 'box', [0.2, 0.2, 0.01], [0, 0, 0.5], static=True)  # 2 cm 판
    s = w.add_object('granite', 'sphere', 0.01, [0, 0, 0.7]); w.core.set_velocity(w.objects[s]['body'], np.array([0, 0, -10.0], np.float32), np.zeros(3, np.float32))
    for _ in range(30): w.control_tick(np.zeros((0, 31), np.float32))
    assert w.core.poses64(np.array([w.objects[s]['body']], np.uint32))[0][2] > 0.5   # 판 위에 있다
    boxes = [w.add_object('granite', 'box', [0.05, 0.05, 0.05], [2, 2, 0.0505 + 0.101 * i]) for i in range(5)]
    for _ in range(2000): w.control_tick(np.zeros((0, 31), np.float32))     # 20초
    X = w.core.poses64(np.array([w.objects[o]['body'] for o in boxes], np.uint32))
    assert np.abs(X[:, 7:10]).max() <= 1e-5 and np.allclose(X[:, :2], [2, 2], atol=2e-3)
    assert (np.diff(X[:, 2]) > 0.1 - 1e-3).all()                              # 관통 ≤ 1 mm


@pytest.fixture(scope='module')
def exp01_run():
    sc = exp01.build(); rec = {}
    exp01.step(sc, exp01.script(sc, rec))
    return sc, rec


def test_exp01_flake_with_edge(exp01_run):
    sc, rec = exp01_run; w = sc['world']
    assert rec['flake'] is not None and rec['strikes'] <= 10
    assert not rec['released']                                                # 타격에서 망치를 놓치지 않는다(30 ms 창, A33)
    g = w.geom.get(rec['flake']); assert max_dim(g['V']) >= D9
    import trimesh
    ang = np.degrees(trimesh.Trimesh(g['V'], g['F'], process=False).face_adjacency_angles.max())
    assert 180 - ang <= 40                                                    # 날(쐐기각 ≤ 40°)


def test_exp01_flake_cuts_wood(exp01_run):
    sc, rec = exp01_run; w = sc['world']
    assert rec['picked'] and rec['cut_s'] is not None, rec
    pieces = exp01.wood_pieces(w); assert len(pieces) == 2
    assert ('dust', 'wood') in w.ledger.index and w.ledger[('dust', 'wood')] > 0   # 홈은 톱밥
    w.ledger.check_closed(); w.check_state()
