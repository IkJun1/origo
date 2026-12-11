"""쪼그리기·눕기 전환의 렌더 비용(A150). 기준(돌리기 전에 적음):
- 한 프레임에 몸통 메시가 둘 와도 고개 조각 엔티티는 그대로다(전에는 둘째 메시가 지워 프레임마다 새로 만들었다).
- 깊이 d1 → d2 → d1이면 d1 엔티티를 다시 쓰고 skin.parts를 다시 부르지 않는다.
- 다시 쓴 엔티티로 그린 영상은 같은 상태를 새로 만든 장면의 영상과 비트 같다."""
import numpy as np
from origo.w_world.world import World
from origo.w_world.runner import package, slot
from origo.o_optics import scene as SC, skin
from origo.i_interface import body_spec as bs
from origo.k_mech.agents import CAPSULE


def _setup():
    w = World(seed=0, threads=2); w.add_agent(0, 0, 0); tb = w.agents[0]['torso']
    return w, tb, int(slot(tb))


def _tris(w, tb, d):
    w.core.reshape(tb, CAPSULE, np.asarray(bs.torso_capsule(float(d)), np.float32)); return w.core.triangles(tb)


def test_head_kept_and_skin_reused(monkeypatch):
    w, tb, s = _setup(); pkg = package(w); rs = SC.RenderScene(pkg, max(pkg['meshes']) + 1)
    d1, d2 = 0.5, 0.6; head0 = rs.head[s][0]
    rs.apply(('mesh', s, 1, _tris(w, tb, 0.45), None, None)); rs.apply(('mesh', s, 2, _tris(w, tb, d1), None, None)); rs.flush()
    assert rs.head[s][0] is head0                                   # 메시 둘이 와도 고개 조각을 다시 만들지 않는다
    e1 = rs.ent[s]
    rs.apply(('mesh', s, 3, _tris(w, tb, d2), None, None)); rs.flush(); assert rs.ent[s] is not e1
    n = [0]; parts = skin.parts
    monkeypatch.setattr(skin, 'parts', lambda *a: (n.__setitem__(0, n[0] + 1), parts(*a))[1])
    rs.apply(('mesh', s, 4, _tris(w, tb, d1), None, None)); rs.flush()
    assert rs.ent[s] is e1 and n[0] == 0 and rs.head[s][0] is head0


def test_reused_skin_draws_the_same():
    w, tb, s = _setup(); pkg = package(w); rs = SC.RenderScene(pkg, max(pkg['meshes']) + 1, shadows=True); sp = rs.sapien
    sp.render.set_picture_format('Color', 'r8g8b8a8unorm')
    def shot(r):
        P = np.zeros((max(pkg['meshes']) + 1, 7), np.float32); P[:, 3] = 1
        b = np.array(w.core.ids(), np.uint32); X = w.core.poses64(b); P[[int(slot(x)) for x in b]] = X[:, :7]
        r.update(P, np.full(len(P), -1, np.int64), np.ones(len(P), bool), False)
        c = r.scene.get_cameras()[0] if r.scene.get_cameras() else r.scene.add_camera('eye', 128, 128, 1.2, 0.05, 200.0)
        c.set_local_pose(sp.Pose([1.5, 0.0, 1.0 + w.ground(0, 0)], [0, 0, 0, 1])); r.scene.update_render(); c.take_picture()
        return c.get_picture('Color')[..., :3].copy()
    for i, d in enumerate((0.5, 0.6, 0.5)): rs.apply(('mesh', s, 10 + i, _tris(w, tb, d), None, None)); rs.flush()
    a = shot(rs)
    fresh = SC.RenderScene(package(w), max(pkg['meshes']) + 1, shadows=True); b = shot(fresh)
    assert np.array_equal(a, b)
