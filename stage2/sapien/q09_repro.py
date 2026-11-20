"""질문 9: 저장 -> 복원 -> 계속 실행이 연속 실행과 비트 동일한가. 스레드 수, 강화 결정론, 형상 변경, 다른 프로세스.
기준: A 등급(자세·속도 비트 동일). 장면: 상자·구 200개를 쏟아 2초(dt 2 ms).
복원: 새 장면을 같은 순서로 다시 만들고 unpack(pack은 상태만 담는다)."""
from common import *
from scenes import *
import hashlib, subprocess

DT, T = 0.002, 2.0
N = int(T / DT)


def build(workers=0, det=False, sleep=0.005):
    scene, px = make(DT, workers=workers, det=det, sleep=sleep)
    scene.add_ground(0, render=False, material=mat(MU))
    ents = []
    for k, a, p in pile():
        ents.append(box(scene, [a] * 3, p, mat(MU), RHO) if k == 'box' else sphere(scene, a, p, mat(MU), RHO))
    return scene, px, ents


def h(ents):
    b = b''.join(np.asarray(e.pose.p, np.float32).tobytes() + np.asarray(e.pose.q, np.float32).tobytes() + np.asarray(c.linear_velocity, np.float32).tobytes() for e, c in ents)
    return hashlib.sha256(b).hexdigest()[:16]


def run(workers=0, det=False, save_at=None, change_at=None, sleep=0.005):
    scene, px, ents = build(workers, det, sleep)
    extra = []
    for i in range(N):
        if change_at is not None and i == change_at:
            extra.append(box(scene, [0.03, 0.02, 0.01], [0, 0, 1.5], mat(MU), RHO))
        if save_at is not None and i == save_at:
            blob = px.pack()
            scene, px, ents = build(workers, det, sleep)
            if change_at is not None and change_at <= save_at:
                extra = [box(scene, [0.03, 0.02, 0.01], [0, 0, 1.5], mat(MU), RHO)]
            px.unpack(blob)
        px.step()
    return h(ents + extra)


if '--child' in sys.argv:
    print(run(workers=int(sys.argv[2]))); sys.exit()

rows = []
for det in [False, True]:
    ref = run(det=det)
    t0 = time.perf_counter(); r2 = run(det=det); wall = time.perf_counter() - t0
    rows.append(dict(det=det, case='continuous, rerun', hash=r2, equal=r2 == ref, rtf=T / wall))
    for name, kw in [('save/restore (rebuild + unpack)', dict(save_at=N // 2)), ('workers 4', dict(workers=4)), ('workers 8', dict(workers=8)),
                     ('sleep off: save/restore', dict(save_at=N // 2, sleep=0.0))]:
        rr = ref if 'sleep off' not in name else run(det=det, sleep=0.0)
        hh = run(det=det, **kw); rows.append(dict(det=det, case=name, hash=hh, equal=hh == rr))
    refc = run(det=det, change_at=N // 5)
    for name, kw in [('change, rerun', dict(change_at=N // 5)), ('change + save/restore', dict(change_at=N // 5, save_at=N // 2))]:
        hh = run(det=det, **kw); rows.append(dict(det=det, case=name, hash=hh, equal=hh == refc))
# 복원 두 번이 서로 같은가(재생 재현)
a, b = run(save_at=N // 2), run(save_at=N // 2)
rows.append(dict(det=False, case='restore twice, equal to each other', hash=a, equal=a == b))
ref = run()
for nt in [0, 8]:
    out = subprocess.run([sys.executable, __file__, '--child', str(nt)], capture_output=True, text=True).stdout.strip().splitlines()[-1]
    rows.append(dict(det=False, case=f'separate process, workers {nt}', hash=out, equal=out == ref))
# 5,200개 장면을 다시 만드는 비용(복원 절차의 비용)
t0 = time.perf_counter()
scene, px = make(DT, sleep=0.005)
for i in range(5200): box(scene, [0.05] * 3, [(i % 73) * 0.3, (i // 73) * 0.3, 0.05], mat(MU), RHO)
rows.append(dict(case='rebuild 5200 boxes', ms=(time.perf_counter() - t0) * 1e3))
save('q09_repro', rows, dt=DT, criteria='bitwise equal pose+velocity after 2 s')
