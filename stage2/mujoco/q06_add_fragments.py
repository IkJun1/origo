"""질문 6: 물체 5,200개 장면에 조각 1개/10개 추가(mjSpec + recompile). 기준: 사건당 <= 50 ms, 잠든 물체가 깨지 않음.
보충: 받침을 지우고 재컴파일하면 위의 잠든 물체가 떨어지는가(질문 4의 (2b))."""
from common import *
from scenes import *
import manifold3d as m3

DT, S = 0.005, 0.05
G_ = mujoco.mjtGeom


def build(n_sleep, n_awake):
    s = mujoco.MjSpec()
    s.option.timestep = DT
    s.option.enableflags |= int(mujoco.mjtEnableBit.mjENBL_SLEEP)
    s.worldbody.add_geom(type=G_.mjGEOM_PLANE, size=[0, 0, 1], friction=[MU, 0.005, 0.0001])
    side = int(np.ceil(np.sqrt(n_sleep + n_awake)))
    for i in range(n_sleep + n_awake):
        b = s.worldbody.add_body(pos=[(i % side) * 0.3, (i // side) * 0.3, S], name=f'b{i}')
        b.add_freejoint()
        b.add_geom(type=G_.mjGEOM_BOX, size=[S, S, S], density=RHO, friction=[MU, 0.005, 0.0001])
        if i >= n_sleep: b.sleep = mujoco.mjtSleepPolicy.mjSLEEP_NEVER
    m = s.compile()
    d = mujoco.MjData(m)
    for _ in range(int(2.0 / DT)): mujoco.mj_step(m, d)
    return s, m, d


def add_fragment(s, k):
    verts = m3.Manifold.hull_points(np.array(stone_points(k, 0.03))).to_mesh64().vert_properties[:, :3]
    s.add_mesh(name=f'fm{k}', uservert=verts.flatten())
    b = s.worldbody.add_body(pos=[-1 - 0.1 * (k % 10), 0.1 * (k // 10), 0.05], name=f'f{k}')
    b.add_freejoint()
    b.add_geom(type=G_.mjGEOM_MESH, meshname=f'fm{k}', density=RHO, friction=[MU, 0.005, 0.0001])


rows, k = [], 0
for n_sleep, n_awake in [(0, 200), (1000, 200), (5000, 200)]:
    s, m, d = build(n_sleep, n_awake)
    t0 = time.perf_counter(); s.compile(); t_full = (time.perf_counter() - t0) * 1e3
    for nadd in [1, 10, 1, 10]:
        asleep0 = int(m.nbody - d.nbody_awake)
        qpos0 = d.qpos.copy()
        t0 = time.perf_counter()
        for _ in range(nadd):
            add_fragment(s, k); k += 1
        m, d = s.recompile(m, d)
        ms = (time.perf_counter() - t0) * 1e3
        kept = bool(np.array_equal(qpos0, d.qpos[:len(qpos0)]))
        mujoco.mj_step(m, d)
        asleep1 = int(m.nbody - d.nbody_awake)
        for _ in range(100): mujoco.mj_step(m, d)
        rows.append(dict(test='add', bodies=n_sleep + n_awake, added=nadd, ms=ms, full_compile_ms=t_full, asleep_before=asleep0, asleep_after_1step=asleep1,
                         asleep_after_100steps=int(m.nbody - d.nbody_awake), state_preserved=kept, ok=bool(ms <= 50 and asleep1 >= asleep0)))

# 보충: 쌓인 두 상자가 잠든 뒤 아래 것을 지우고 재컴파일
s = mujoco.MjSpec(); s.option.timestep = DT; s.option.enableflags |= int(mujoco.mjtEnableBit.mjENBL_SLEEP)
s.worldbody.add_geom(type=G_.mjGEOM_PLANE, size=[0, 0, 1])
bs = []
for i in range(2):
    b = s.worldbody.add_body(pos=[0, 0, S + 2 * S * i], name=f'b{i}'); b.add_freejoint(); b.add_geom(type=G_.mjGEOM_BOX, size=[S, S, S], density=RHO); bs.append(b)
m = s.compile(); d = mujoco.MjData(m)
for _ in range(int(2.0 / DT)): mujoco.mj_step(m, d)
asleep = int(m.nbody - d.nbody_awake)
s.delete(bs[0]); m, d = s.recompile(m, d)
for _ in range(int(1.0 / DT)): mujoco.mj_step(m, d)
rows.append(dict(test='support_deleted', asleep_before=asleep, upper_z=d.qpos[2], ok=bool(d.qpos[2] < 2 * S)))
save('q06_add_fragments', rows, dt=DT, criteria='<=50 ms per event, sleepers stay asleep')
