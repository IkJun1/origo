"""질문 4: 잠든 물체 5,000개의 비용과 깨우기 함정.
기준: (1) 맞은 뒤 50 ms 안에 움직임 (2) 받침이 없어지면 떨어짐 (3) 힘을 받으면 움직임 (4) 정지 뒤 다시 잠듦."""
from common import *
from scenes import *

DT = 0.005
S = 0.05   # 상자 반변


def build(n, sleep, extra=''):
    side = int(np.ceil(np.sqrt(n)))
    bodies = ''.join(f'<body pos="{(i % side) * 0.3} {(i // side) * 0.3} {S}"><freejoint/><geom type="box" size="{S} {S} {S}" density="{RHO}" friction="{MU}"/></body>' for i in range(n))
    return load(f'<mujoco><option timestep="{DT}"><flag sleep="{"enable" if sleep else "disable"}"/></option><worldbody><geom type="plane" size="0 0 1" friction="{MU}"/>{bodies}{extra}</worldbody></mujoco>')


def ms_per_step(m, d, n=400):
    t0 = time.perf_counter()
    for _ in range(n): mujoco.mj_step(m, d)
    return (time.perf_counter() - t0) / n * 1e3


rows = []
for n in [0, 200, 5000]:
    for sleep in [False, True]:
        m, d = build(n, sleep)
        t_sleep = None
        for i in range(int(3.0 / DT)):
            mujoco.mj_step(m, d)
            if sleep and t_sleep is None and n and d.nbody_awake <= 1: t_sleep = d.time
        rows.append(dict(test='cost', n=n, sleep=sleep, ms_per_step=ms_per_step(m, d), awake=int(d.nbody_awake), time_to_sleep_s=t_sleep))

# 함정: 상자 A(바닥) 위에 B, 옆에 C. 모두 잠든 뒤 시험한다.
extra = f'''<body name="A" pos="-1 0 {S}"><freejoint/><geom type="box" size="{S} {S} {S}" density="{RHO}"/></body>
<body name="B" pos="-1 0 {3*S}"><freejoint/><geom type="box" size="{S} {S} {S}" density="{RHO}"/></body>
<body name="C" pos="-2 0 {S}"><freejoint/><geom type="box" size="{S} {S} {S}" density="{RHO}"/></body>
<body name="ball" pos="-3 0 {S}"><freejoint/><geom type="sphere" size="0.03" density="{RHO}"/></body>'''


def fresh():
    m, d = build(0, True, extra)
    for _ in range(int(3.0 / DT)): mujoco.mj_step(m, d)
    return m, d


def adr(m, name): return m.jnt_qposadr[m.body_jntadr[m.body(name).id]], m.jnt_dofadr[m.body_jntadr[m.body(name).id]]


m, d = fresh()
asleep0 = int(m.nbody - d.nbody_awake)
# (1) 공이 C를 5 m/s로 친다
qa, va = adr(m, 'ball'); qc, vc = adr(m, 'C')
d.qvel[va] = 5.0
t_hit = t_move = None
for _ in range(int(1.0 / DT)):
    mujoco.mj_step(m, d)
    if t_hit is None and d.qpos[qa] + 0.03 >= d.qpos[qc] - S: t_hit = d.time
    if t_hit is not None and t_move is None and abs(d.qvel[vc]) > 1e-3: t_move = d.time
rows.append(dict(test='1_hit', asleep_before=asleep0, delay_ms=None if t_move is None else (t_move - t_hit) * 1e3, ok=bool(t_move is not None and t_move - t_hit <= 0.05)))
# (4) 다시 잠드는가
for _ in range(int(5.0 / DT)): mujoco.mj_step(m, d)
rows.append(dict(test='4_resleep', awake_after_5s=int(d.nbody_awake), tree_asleep=d.tree_asleep.tolist(), ok=bool(d.tree_asleep[2] >= 0)))  # 맞은 상자 C만 본다(공은 계속 구른다)
# (2) 받침 A를 옆으로 옮긴다(상태 쓰기). B가 떨어지는가
m, d = fresh()
qa, _ = adr(m, 'A'); qb, _ = adr(m, 'B')
d.qpos[qa + 1] += 1.0
for _ in range(int(1.0 / DT)): mujoco.mj_step(m, d)
rows.append(dict(test='2_support_moved_by_qpos', B_z=d.qpos[qb + 2], ok=bool(d.qpos[qb + 2] < 2 * S)))
# (2b) 받침 A를 mjSpec에서 지우고 다시 컴파일
# (질문 6 스크립트에서 잰다)
# (3) 잠든 C에 외력
m, d = fresh()
qc, vc = adr(m, 'C')
d.xfrc_applied[m.body('C').id, 0] = 50.0
for _ in range(int(0.5 / DT)): mujoco.mj_step(m, d)
rows.append(dict(test='3_xfrc_on_sleeping', C_dx=d.qpos[qc] + 2.0, ok=bool(abs(d.qpos[qc] + 2.0) > 1e-3)))
m, d = fresh()
d.qfrc_applied[vc] = 50.0
for _ in range(int(0.5 / DT)): mujoco.mj_step(m, d)
rows.append(dict(test='3_qfrc_on_sleeping', C_dx=d.qpos[qc] + 2.0, ok=bool(abs(d.qpos[qc] + 2.0) > 1e-3)))
save('q04_sleep', rows, dt=DT)
