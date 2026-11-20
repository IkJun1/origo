"""질문 9: 저장 -> 복원 -> 계속 실행이 연속 실행과 비트 동일한가. 형상 변경이 낀 구간, 스레드 수 변경, 다른 프로세스.
기준: A 등급(qpos·qvel 비트 동일). 장면: 상자·구 200개를 쏟아 2초(dt 2 ms, 잠들기 켬)."""
from common import *
from scenes import *
import hashlib, subprocess, tempfile

DT, T = 0.002, 2.0
N = int(T / DT)
G_ = mujoco.mjtGeom


SLEEP = [True]


def spec():
    s = mujoco.MjSpec(); s.option.timestep = DT
    s.option.cone = mujoco.mjtCone.mjCONE_ELLIPTIC; s.option.impratio = 100
    if SLEEP[0]: s.option.enableflags |= int(mujoco.mjtEnableBit.mjENBL_SLEEP)
    s.worldbody.add_geom(type=G_.mjGEOM_PLANE, size=[0, 0, 1], friction=[MU, 0.005, 0.0001])
    for i, (k, a, p) in enumerate(pile()):
        b = s.worldbody.add_body(name=f'o{i}', pos=p); b.add_freejoint()
        b.add_geom(type=G_.mjGEOM_BOX if k == 'box' else G_.mjGEOM_SPHERE, size=[a, a, a], density=RHO, friction=[MU, 0.005, 0.0001], solref=[2 * DT, 1])
    return s


def add_frag(s, k):
    b = s.worldbody.add_body(name=f'f{k}', pos=[0.0, 0.0, 1.5 + 0.1 * k]); b.add_freejoint()
    b.add_geom(type=G_.mjGEOM_BOX, size=[0.03, 0.02, 0.01], density=RHO, solref=[2 * DT, 1])


def h(d): return hashlib.sha256(d.qpos.tobytes() + d.qvel.tobytes()).hexdigest()[:16]


def run(nthread=0, save_at=None, sig=None, change_at=None, copydata=False):
    s = spec(); m = s.compile(); d = mujoco.MjData(m)
    if nthread: mujoco.mju_threadpool(d, nthread)
    for i in range(N):
        if change_at is not None and i == change_at:
            add_frag(s, 0); m, d = s.recompile(m, d)
            if nthread: mujoco.mju_threadpool(d, nthread)
        if save_at is not None and i == save_at and copydata:   # 같은 프로세스 안의 전체 MjData 복사(직렬화 API 없음)
            d2 = mujoco.MjData(m); mujoco.mj_copyData(d2, m, d); d = d2
        elif save_at is not None and i == save_at:
            st = np.zeros(mujoco.mj_stateSize(m, sig)); mujoco.mj_getState(m, d, st, sig)
            path = os.path.join(tempfile.mkdtemp(), 'm.mjb'); mujoco.mj_saveModel(m, path)
            m = mujoco.MjModel.from_binary_path(path); d = mujoco.MjData(m)      # 새 모델·데이터 = 다른 프로세스에서 복원하는 것과 같은 상태
            if nthread: mujoco.mju_threadpool(d, nthread)
            mujoco.mj_setState(m, d, st, sig)
        mujoco.mj_step(m, d)
    return d


if '--child' in sys.argv:
    print(h(run(nthread=int(sys.argv[2])))); sys.exit()

INT, PHY = int(mujoco.mjtState.mjSTATE_INTEGRATION), int(mujoco.mjtState.mjSTATE_PHYSICS)
ref = h(run())
t0 = time.perf_counter(); run(); wall = time.perf_counter() - t0
rows = [dict(case='continuous, rerun', hash=ref, equal=True, rtf=T / wall)]
cases = [('save/restore INTEGRATION (warmstart 포함)', dict(save_at=N // 2, sig=INT)),
         ('save/restore PHYSICS (warmstart 없음)', dict(save_at=N // 2, sig=PHY)),
         ('threads 4', dict(nthread=4)), ('threads 8', dict(nthread=8)),
         ('threads 8 + save/restore INTEGRATION', dict(nthread=8, save_at=N // 2, sig=INT))]
for name, kw in cases:
    hh = h(run(**kw)); rows.append(dict(case=name, hash=hh, equal=hh == ref))
rows.append(dict(case='mj_copyData in-process', hash=h(run(save_at=N // 2, copydata=True)), equal=h(run(save_at=N // 2, copydata=True)) == ref))
# 잠들기를 끈 경우
SLEEP[0] = False
ref_ns = h(run())
for name, kw in [('sleep off: save/restore INTEGRATION', dict(save_at=N // 2, sig=INT)), ('sleep off: threads 8 + save/restore', dict(nthread=8, save_at=N // 2, sig=INT)),
                 ('sleep off: change + save/restore', dict(change_at=N // 5, save_at=N // 2, sig=INT))]:
    r0 = ref_ns if 'change' not in name else h(run(change_at=N // 5))
    hh = h(run(**kw)); rows.append(dict(case=name, hash=hh, equal=hh == r0))
SLEEP[0] = True
# 형상 변경(0.4초에 조각 추가) 낀 구간
refc = h(run(change_at=N // 5))
for name, kw in [('change, rerun', dict(change_at=N // 5)), ('change + save/restore INTEGRATION', dict(change_at=N // 5, save_at=N // 2, sig=INT)),
                 ('change + threads 8', dict(change_at=N // 5, nthread=8))]:
    hh = h(run(**kw)); rows.append(dict(case=name, hash=hh, equal=hh == refc))
# 다른 프로세스
for nt in [0, 8]:
    out = subprocess.run([sys.executable, __file__, '--child', str(nt)], capture_output=True, text=True).stdout.strip()
    rows.append(dict(case=f'separate process, threads {nt}', hash=out, equal=out == ref))
save('q09_repro', rows, dt=DT, criteria='bitwise equal qpos+qvel after 2 s')
