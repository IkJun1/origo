"""자연 채우기와 세계 보기(A96·A97). 기준은 돌리기 전에 적었다(재현 비트 동일, 장부 A):
- `World(nature=True)`는 원점 청크에 나무(줄기·수관, 움직이지 않음)·죽은 가지·송진·돌·큰 바위를 둔다. 나무 ≥ 20, 돌 ≥ 100.
  야영지(반경 15 m) 안에는 자연물이 없다. 만든 뒤 깨어 있는 몸체가 없다. 같은 시드 두 세계는 상태 해시가 같고, 다른 시드는 다르다.
- 상세 창을 옆 청크로 옮기면 그 청크가 채워지고, 돌아오면 원점 청크는 다시 채우지 않고 얼렸던 것을 되살린다(물체 수 그대로).
- 저장 → 복원 → 계속이 비트 동일하다(자연 상태 포함). 장부 닫힘.
- 지도: 64 px × 8 = 512 × 512 RGB, 상세 창 칸 테두리가 노랑이다.
- 자유 시점: w를 1초 누르면 3 m, Shift와 함께면 15 m 간다. 왼쪽 화살표 1초 = 60°.
- 개체 없는 세계에서 자유 시점이 다른 청크로 가면 상세 창이 그 청크로 옮겨 간다(Runner.follow_camera)."""
import numpy as np
from wsim.w_world.world import World
from wsim.w_world.runner import Runner


def test_nature_fills_origin_chunk_deterministically():
    a, b, c = World(seed=0, threads=2, nature=True), World(seed=0, threads=2, nature=True), World(seed=1, threads=2, nature=True)
    n = a.nature.counts[(0, 0)]; assert n['tree'] >= 20 and n['stone'] >= 100, n
    assert a.state_hash() == b.state_hash() and a.state_hash() != c.state_hash()
    assert not [x for x in a.core.active_ids() if x in a.body_obj]
    X = a.core.poses64(np.array([o['body'] for o in a.objects.values()], np.uint32))[:, :2]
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
    from wsim.i_interface.observer import fly_held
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
    from wsim.w_world.nature import stream_segments
    from wsim.w_world import terrain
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
