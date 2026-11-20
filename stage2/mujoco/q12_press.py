"""질문 12: 누르며 움직이기 100회. 손(6자유도 서보, 질문 11과 같은 손)이 갈돌을 쥐고 고정 판을 20 N으로 누르며 10 cm를 0.2 m/s로 왕복.
기준: 법선력 평균 20 N +-15%, 미끄럼 거리가 명령 경로(100 x 0.2 m)의 +-10%. 계산 시간·실시간 대비를 잰다. 인자: dt"""
from common import *
from scenes import *

DT = float(sys.argv[1]) if len(sys.argv) > 1 else 0.002
CONTACT = sys.argv[2] if len(sys.argv) > 2 else 'stiff'   # stiff = solref 2*dt, default = MuJoCo 기본 0.02
G_ = mujoco.mjtGeom
KP, FMAX, KR, TMAX = 3000.0, 300.0, 60.0, 30.0
KV = 2 * np.sqrt(KP * 1.0)
s = mujoco.MjSpec(); s.option.timestep = DT
s.option.cone = mujoco.mjtCone.mjCONE_ELLIPTIC; s.option.impratio = 100
s.default.geom.solref = [2 * DT, 1] if CONTACT == 'stiff' else [0.02, 1]; s.default.geom.friction = [MU, 0.005, 0.0001]
s.worldbody.add_geom(type=G_.mjGEOM_PLANE, size=[0, 0, 1])
s.worldbody.add_geom(name='slab', type=G_.mjGEOM_BOX, size=SLAB, pos=SLAB_POS)
top = SLAB_POS[2] + SLAB[2]
H0 = np.array([SLAB_POS[0], 0.0, top + 2 * GRIND_STONE[2] + ARM['hand'][2] + 0.005])
b = s.worldbody.add_body(name='H', pos=H0)
for ax, typ in [((1, 0, 0), 'slide'), ((0, 1, 0), 'slide'), ((0, 0, 1), 'slide'), ((1, 0, 0), 'hinge'), ((0, 1, 0), 'hinge'), ((0, 0, 1), 'hinge')]:
    jn = f'{typ[0]}{ax.index(1)}'
    b.add_joint(name=jn, type=mujoco.mjtJoint.mjJNT_SLIDE if typ == 'slide' else mujoco.mjtJoint.mjJNT_HINGE, axis=ax, armature=0.0 if typ == 'slide' else 0.01)
    kp, fl, kv = (KP, FMAX, KV) if typ == 'slide' else (KR, TMAX, 2 * np.sqrt(KR * 0.05))
    s.add_actuator(name=jn, target=jn, trntype=mujoco.mjtTrn.mjTRN_JOINT, gaintype=mujoco.mjtGain.mjGAIN_FIXED, gainprm=[kp] + [0] * 9,
                   biastype=mujoco.mjtBias.mjBIAS_AFFINE, biasprm=[0, -kp, -kv] + [0] * 7, forcerange=[-fl, fl], forcelimited=True)
b.add_geom(type=G_.mjGEOM_BOX, size=ARM['hand'], mass=0.5, contype=2, conaffinity=2)
g = s.worldbody.add_body(name='G', pos=H0 - [0, 0, ARM['hand'][2] + GRIND_STONE[2] + 0.001]); g.add_freejoint()
g.add_geom(name='grind', type=G_.mjGEOM_BOX, size=GRIND_STONE, density=RHO)
s.add_exclude(bodyname1='H', bodyname2='G')
s.add_equality(type=mujoco.mjtEq.mjEQ_WELD, name1='H', name2='G', objtype=mujoco.mjtObj.mjOBJ_BODY, active=True, solref=[2 * DT, 1], data=[0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1])
m = s.compile(); d = mujoco.MjData(m)
act = {m.actuator(i).name: i for i in range(m.nu)}
mg = (0.5 + m.body_mass[m.body('G').id]) * 9.81
sg, slab = m.geom('grind').id, m.geom('slab').id
gbid = m.body('G').id
# 누르는 깊이: 서보가 용수철이므로 목표를 접촉면보다 (F + 무게)/KP만큼 아래에 둔다. 무게는 앞먹임으로 지운다
z_contact = H0[2] - 0.004   # 처음 틈 4 mm(첫 판은 1 mm로 잘못 둬 정지 법선력이 10.8 N이었다)
t, Fn, slide, nstep, Fs = 0.0, [], 0.0, 0, []
T_total = N_STROKES * 2 * STROKE / STROKE_V
t0 = time.perf_counter()
while t < T_total + 0.5:
    x, vx = stroke_x(max(0.0, t - 0.5)) if t >= 0.5 else (SLAB_POS[0], 0.0)
    zt = z_contact - PRESS_F / KP
    d.ctrl[act['s0']] = x - H0[0] + KV / KP * vx
    d.ctrl[act['s1']] = 0.0
    d.ctrl[act['s2']] = zt - H0[2] + mg / KP
    mujoco.mj_step(m, d); t += DT
    f = 0.0
    for c in range(d.ncon):
        if set(d.contact.geom[c]) == {sg, slab}:
            f6 = np.zeros(6); mujoco.mj_contactForce(m, d, c, f6); f += f6[0]
    if 0.3 <= t < 0.5: Fs.append(f)       # 미끄러지기 전(정지)
    if t >= 0.5:
        Fn.append(f)
        v6 = np.zeros(6); mujoco.mj_objectVelocity(m, d, mujoco.mjtObj.mjOBJ_BODY, gbid, v6, 0)
        slide += np.linalg.norm(v6[3:5]) * DT
wall = time.perf_counter() - t0
Fn = np.array(Fn)
row = dict(dt=DT, contact=CONTACT, strokes=N_STROKES, sim_s=T_total, wall_s=wall, rtf=(T_total + 0.5) / wall, ms_per_stroke=wall / N_STROKES * 1e3,
           Fn_static=float(np.mean(Fs)), Fn_mean=float(Fn.mean()), Fn_std=float(Fn.std()), Fn_err=float(Fn.mean() / PRESS_F - 1), slide_m=slide, slide_cmd_m=N_STROKES * 2 * STROKE,
           slide_err=slide / (N_STROKES * 2 * STROKE) - 1, frac_steps_no_contact=float((Fn <= 0).mean()), nan=bool(np.isnan(d.qpos).any()))
row['ok'] = bool(abs(row['Fn_err']) <= 0.15 and abs(row['slide_err']) <= 0.10 and not row['nan'])
save(f'q12_press_{DT}_{CONTACT}', [row], criteria='Fn mean within 15%, slide within 10%')
