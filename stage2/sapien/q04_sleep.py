"""질문 4: 잠든 물체 5,000개의 비용과 깨우기 함정.
기준: (1) 맞은 뒤 50 ms 안에 움직임 (2) 받침이 없어지면 떨어짐 (3) 힘을 받으면 움직임 (4) 정지 뒤 다시 잠듦."""
from common import *
from scenes import *

DT = 0.005
S = 0.05


def build(n, sleep, workers=0):
    scene, px = make(DT, sleep=0.005 if sleep else 0.0, workers=workers)
    scene.add_ground(0, render=False, material=mat(MU))
    side = int(np.ceil(np.sqrt(max(n, 1))))
    acts = [box(scene, [S] * 3, [(i % side) * 0.3, (i // side) * 0.3, S], mat(MU), RHO) for i in range(n)]
    return scene, px, acts


def ms_per_step(px, n=400):
    t0 = time.perf_counter()
    for _ in range(n): px.step()
    return (time.perf_counter() - t0) / n * 1e3


rows = []
for workers in [0, 8]:
    for n in [0, 200, 5000]:
        for sleep in [False, True]:
            scene, px, acts = build(n, sleep, workers)
            t_sleep = None
            for i in range(int(3.0 / DT)):
                px.step()
                if sleep and t_sleep is None and n and i % 20 == 0 and all(c.is_sleeping for a, c in acts): t_sleep = i * DT
            rows.append(dict(test='cost', n=n, sleep=sleep, workers=workers, ms_per_step=ms_per_step(px), awake=sum(not c.is_sleeping for a, c in acts), time_to_sleep_s=t_sleep))


def fresh():
    scene, px, _ = build(0, True)
    A = box(scene, [S] * 3, [-1, 0, S], mat(MU), RHO); B = box(scene, [S] * 3, [-1, 0, 3 * S], mat(MU), RHO)
    C = box(scene, [S] * 3, [-2, 0, S], mat(MU), RHO); ball = sphere(scene, 0.03, [-3, 0, S], mat(MU), RHO)
    for _ in range(int(3.0 / DT)): px.step()
    return scene, px, A, B, C, ball


scene, px, A, B, C, ball = fresh()
asleep0 = sum(x[1].is_sleeping for x in (A, B, C, ball))
ball[1].set_linear_velocity([5, 0, 0])
t_hit = t_move = None
for i in range(int(1.0 / DT)):
    px.step(); t = (i + 1) * DT
    if t_hit is None and ball[0].pose.p[0] + 0.03 >= C[0].pose.p[0] - S - 1e-3: t_hit = t
    if t_hit is not None and t_move is None and abs(C[1].linear_velocity[0]) > 1e-3: t_move = t
rows.append(dict(test='1_hit', asleep_before=asleep0, delay_ms=None if t_move is None else (t_move - t_hit) * 1e3, ok=bool(t_move is not None and t_move - t_hit <= 0.05)))
for _ in range(int(5.0 / DT)): px.step()
rows.append(dict(test='4_resleep', asleep_after_5s=sum(x[1].is_sleeping for x in (A, B, C, ball)), ok=bool(C[1].is_sleeping)))  # 맞은 상자 C만 본다(공은 계속 구른다)
# (2) 받침 A를 자세 쓰기로 옮긴다
scene, px, A, B, C, ball = fresh()
p = A[0].pose; A[0].set_pose(sapien.Pose(p.p + [0, 1, 0], p.q))
for _ in range(int(1.0 / DT)): px.step()
rows.append(dict(test='2_support_moved_by_set_pose', B_z=B[0].pose.p[2], ok=bool(B[0].pose.p[2] < 2 * S)))
# (2b) 받침 A를 장면에서 지운다
scene, px, A, B, C, ball = fresh()
scene.remove_entity(A[0])
for _ in range(int(1.0 / DT)): px.step()
rows.append(dict(test='2_support_removed', B_z=B[0].pose.p[2], ok=bool(B[0].pose.p[2] < 2 * S)))
# (3) 잠든 C에 외력
scene, px, A, B, C, ball = fresh()
for _ in range(int(0.5 / DT)):
    C[1].add_force_at_point([50, 0, 0], C[0].pose.p); px.step()
rows.append(dict(test='3_force_on_sleeping', C_dx=C[0].pose.p[0] + 2.0, ok=bool(abs(C[0].pose.p[0] + 2.0) > 1e-3)))
save('q04_sleep', rows, dt=DT)
