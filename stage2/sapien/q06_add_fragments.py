"""질문 6: 물체 5,200개 장면에 조각 1개/10개 추가. 기준: 사건당 <= 50 ms, 잠든 물체가 깨지 않음.
조각 추가는 볼록 메시 형상(쿠킹 포함) + 엔티티 추가. 보충: 같은 조각을 지우는 비용."""
from common import *
from scenes import *
import manifold3d as m3

DT, S = 0.005, 0.05


def build(n_sleep, n_awake, workers=0):
    scene, px = make(DT, sleep=0.005, workers=workers)
    scene.add_ground(0, render=False, material=mat(MU))
    side = int(np.ceil(np.sqrt(n_sleep + n_awake)))
    acts = [box(scene, [S] * 3, [(i % side) * 0.3, (i // side) * 0.3, S], mat(MU), RHO) for i in range(n_sleep + n_awake)]
    for a, c in acts[n_sleep:]: c.set_sleep_threshold(0.0)       # 깨어 있는 200개
    for _ in range(int(2.0 / DT)): px.step()
    return scene, px, acts


def add_fragment(scene, k):
    verts = m3.Manifold.hull_points(np.array(stone_points(k, 0.03))).to_mesh64().vert_properties[:, :3].astype(np.float32)
    c = physx.PhysxRigidDynamicComponent()
    c.attach(physx.PhysxCollisionShapeConvexMesh(verts, np.ones(3, np.float32), mat(MU)))
    e = sapien.Entity(); e.add_component(c)
    e.set_pose(sapien.Pose([-1 - 0.1 * (k % 10), 0.1 * (k // 10), 0.05]))
    scene.add_entity(e)
    return e, c


rows, k = [], 0
for workers in [0, 8]:
    for n_sleep, n_awake in [(0, 200), (1000, 200), (5000, 200)]:
        scene, px, acts = build(n_sleep, n_awake, workers)
        for nadd in [1, 10, 1, 10]:
            asleep0 = sum(c.is_sleeping for a, c in acts)
            t0 = time.perf_counter()
            new = [add_fragment(scene, k + i) for i in range(nadd)]; k += nadd
            ms_add = (time.perf_counter() - t0) * 1e3
            t0 = time.perf_counter(); px.step(); ms_step1 = (time.perf_counter() - t0) * 1e3
            asleep1 = sum(c.is_sleeping for a, c in acts)
            for _ in range(100): px.step()
            mass_ok = all(c.mass > 0 for e, c in new)
            t0 = time.perf_counter()
            for e, c in new: scene.remove_entity(e)
            ms_remove = (time.perf_counter() - t0) * 1e3
            px.step()
            rows.append(dict(workers=workers, bodies=n_sleep + n_awake, added=nadd, ms_add=ms_add, ms_first_step=ms_step1, ms_remove=ms_remove,
                             asleep_before=asleep0, asleep_after_1step=asleep1, asleep_after_100steps=sum(c.is_sleeping for a, c in acts), mass_ok=mass_ok,
                             ok=bool(ms_add + ms_step1 <= 50 and asleep1 >= asleep0)))
save('q06_add_fragments', rows, dt=DT, criteria='<=50 ms per event (add + first step), sleepers stay asleep')
