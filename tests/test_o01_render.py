"""O01·O04·E: 렌더 프로세스는 물리가 쓴 자세를 그대로 그리고(단정밀도 비트 일치), 낡은 revision을 그리지 않고, 형상이 바뀐 뒤 영상도 바뀐다.
개체 눈의 왼쪽(+y)에 둔 물체는 영상 왼쪽에 보인다(좌우 반전 없음, LESSONS_LEARNED 1절)."""
import numpy as np
from origo.w_world.world import World
from origo.w_world.runner import Runner
from origo.o_optics.bus import E_BAD, E_CHECKED, RENDERED, WRITTEN
from origo.m_matter.geometry import cut_convex


def red_mask(img):
    f = img.astype(float); return (f[..., 0] - f[..., 1] > 30) & (f[..., 0] - f[..., 2] > 40)   # 황토색


def frame(r, n=4):
    for _ in range(n): r.control_tick()
    r.run(0.0)                                                 # 마지막 프레임 렌더까지 기다린다
    return r.bus.latest(0).copy()


def test_render_left_right_shape_change_and_E():
    w = World(seed=0, threads=2); w.add_agent(0, 0, 0)              # 앞 = +x, 왼쪽 = +y
    box = w.add_object('ochre', 'box', [0.15, 0.15, 0.4], [3.0, 1.0, 0.41]); w.ledger.open(('dust', 0))
    for _ in range(80): w.control_tick()
    r = Runner(w, render=True, sound=False, b_procs=False, fake=None, e_every=1)
    try:
        img = frame(r, 8); m = red_mask(img)
        assert m.sum() > 50
        cols = np.nonzero(m)[1]; assert cols.mean() < img.shape[1] / 2      # 왼쪽 물체 → 영상 왼쪽
        b = w.objects[box]['body']; g = w.geom.get(box)
        V, F = cut_convex(g['V'], g['F'], [0, 0, 1], 0.0)                     # 위 절반을 잘라 낸다
        w.geom.edit(box, V, F, w.core, w.ledger, b, ("dust", 0)); w.changed.add(b); r.mesh_changed()
        img2 = frame(r, 8); m2 = red_mask(img2)
        assert 0 < m2.sum() < 0.8 * m.sum()                                  # 형상이 바뀐 뒤 영상도 바뀐다
        assert r.bus.ctr[E_CHECKED] >= 4 and r.bus.ctr[E_BAD] == 0          # 16 제어 틱 = 프레임 5장
        assert r.bus.ctr[RENDERED] == r.bus.ctr[WRITTEN] and r.bus.img_tick[:, 0].max() == r.bus.ctr[WRITTEN]
        w.gaze[0] = 0.4; img3 = frame(r, 8)                                  # 몇 판 그린 뒤 고개를 숙이면 눈 영상도 바뀐다(카메라 묶음이 자세를 첫 판에 묶어 놓았다, A114)
        assert np.abs(img3.astype(int) - img2.astype(int)).mean() > 5, np.abs(img3.astype(int) - img2.astype(int)).mean()
    finally:
        r.close()


def test_head_turn_sees_sideways_without_turning_torso():
    """고개 좌우 돌리기(A125, 기준은 고치기 전에 적었다): 바로 왼쪽(+y, 90°)에 둔 물체는 정면 눈(화각 1.2 rad)에 보이지 않고,
    고개를 왼쪽으로 1.3 rad 돌리면 몸통은 그대로(0.01 rad 안)인 채 보인다(50화소 넘게, 화면 가운데에서 왼쪽). 오른쪽으로 돌리면 보이지 않는다.
    두 귀도 고개를 따라 돈다: 왼쪽으로 돌면 왼쪽 귀는 몸통 기준 뒤(−x 5 cm 넘게), 오른쪽 귀는 앞으로 간다."""
    w = World(seed=0, threads=2); w.add_agent(0, 0, 0)
    w.add_object('ochre', 'box', [0.15, 0.15, 0.4], [0.0, 3.0, 0.41]); w.ledger.open(('dust', 0))
    for _ in range(80): w.control_tick()
    T0 = w.core.poses64(np.array([w.agents[0]['torso']], np.uint32))[0, 3:7]
    r = Runner(w, render=True, sound=False, b_procs=False, fake=None)
    try:
        assert red_mask(frame(r, 8)).sum() == 0
        w.gaze_yaw[0] = 1.3; img = frame(r, 8); m = red_mask(img)
        assert m.sum() > 50 and np.nonzero(m)[1].mean() < img.shape[1] / 2, m.sum()
        T1 = w.core.poses64(np.array([w.agents[0]['torso']], np.uint32))[0, 3:7]
        assert 2 * np.arccos(min(1.0, abs(float(T0 @ T1)))) < 0.01
        _, ears = w.acoustics.heads(); c = w.core.poses64(np.array([w.agents[0]['torso']], np.uint32))[0, :3]
        assert ears[0, 0, 0] - c[0] < -0.05 < 0.05 < ears[0, 1, 0] - c[0], ears[0] - c   # 왼쪽으로 돌면 왼쪽 귀(+y)는 뒤로, 오른쪽 귀는 앞으로
        w.gaze_yaw[0] = -1.3
        assert red_mask(frame(r, 8)).sum() == 0
    finally:
        r.close()


def test_render_many_frames_with_tiles(small_world):
    r = Runner(small_world, render=True, sound=False, b_procs=True, fake=None, e_every=3)
    try:
        r.run(3.0)
        assert r.bus.ctr[E_BAD] == 0 and r.bus.ctr[E_CHECKED] > 10
        assert r.bus.img.std() > 5                                           # 무언가를 그렸다
    finally:
        r.close()


def test_frame_export_skips_bodies_removed_since_last_frame():
    """앞 프레임에 깨어 있던 몸체가 다음 프레임 전에 지워지면(빚은 점토가 새 물체가 됨, 다 탄 장작) 자세 내보내기가 그 몸체를 읽지 않는다.
    고치기 전에는 Jolt 몸체 표에 없는 ID를 읽어 `map::at`으로 죽었다(EXP05를 관찰자로 볼 때)."""
    w = World(seed=0, threads=2); w.add_agent(-1.0, 0, 0)
    w.add_object('granite', 'box', [0.3, 0.3, 0.02], [0, 0, 0.02], static=True)
    objs = [w.add_object('granite', 'box', [0.02, 0.02, 0.02], [0.05 * i, 0, 0.3], sleep_allowed=False) for i in range(3)]
    r = Runner(w, render=True, sound=False, b_procs=False, fake=None)
    try:
        for i in range(40):
            r.control_tick()
            if i in (5, 11, 22): w.remove_object(objs.pop(0), w.dust('granite'))   # 프레임(16틱 = 3.2 제어 틱) 사이 여러 자리에서
        assert not objs
    finally:
        r.close()


def test_agent_eye_sees_sun_shadow():
    """O02 그림자: 눈 뒤(시야 밖) 공중에 띄운 판의 해 그림자가 눈 앞 땅에 떨어져, 판이 없는 같은 장면보다 어두운 곳이 생긴다.
    판 자체는 보이지 않으니 밝아지는 곳은 없어야 한다. 해는 +x 쪽(고도 31°)이라 개체는 −x를 본다.
    어두워짐은 비율로 잰다(A162: 재료 색을 선형으로 바꾸자 땅이 어두워져 세 채널 합 60 문턱을 그림자가 못 넘었다. 그림자 깊이는 두 렌더 모두 −25 %, 넓이 4.2~4.5 %)."""
    imgs = []
    for plate in (False, True):
        w = World(seed=0, threads=2); w.add_agent(0, 0, np.pi)
        L = w.sky.light(0); g = np.array([-6.0, 0.0, 0.0])                    # 그림자 가운데를 눈 앞 6 m 땅에
        if plate: w.add_object('granite', 'box', [1.5, 1.5, 0.05], g + L['dir'] * (8.0 / L['dir'][2]), static=True)
        for _ in range(80): w.control_tick()
        r = Runner(w, render=True, sound=False, b_procs=False, fake=None)
        try: imgs.append(frame(r, 8).astype(int).sum(-1))
        finally: r.close()
    d = imgs[1] - imgs[0]; rel = d / np.maximum(imgs[0], 1)
    assert (rel < -0.15).mean() > 0.03, (rel < -0.15).mean()                 # 15 % 넘게 어두워진 곳이 화면 3% 넘게
    assert (d > 60).mean() < 0.005, (d > 60).mean()
