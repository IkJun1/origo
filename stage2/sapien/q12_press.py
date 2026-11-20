"""질문 12: MuJoCo 쪽 q12_press.py와 같은 장면. 손 = 세계 기준 D6 구동(질문 11과 같은 서보), 갈돌 = 손과 D6 구동으로 쥠.
기준: 법선력 평균 20 N +-15%, 미끄럼 거리 +-10%. 법선력 = 접촉 충격량 / dt. 인자: dt"""
from common import *
from scenes import *

DT = float(sys.argv[1]) if len(sys.argv) > 1 else 0.002
KP, FMAX, KR, TMAX = 3000.0, 300.0, 60.0, 30.0
KV = 2 * np.sqrt(KP * 1.0)
scene, px = make(DT)
scene.add_ground(0, render=False, material=mat(MU))
slab_e, _ = box(scene, SLAB, SLAB_POS, mat(MU), RHO, static=True)
top = SLAB_POS[2] + SLAB[2]
H0 = np.array([SLAB_POS[0], 0.0, top + 2 * GRIND_STONE[2] + ARM['hand'][2] + 0.005])
he, hc = box(scene, ARM['hand'], H0, mat(MU), 0.5 / (8 * np.prod(ARM['hand'])))
for sh in hc.collision_shapes: sh.set_collision_groups([2, 2, 0, 0])
hd = scene.create_drive(None, sapien.Pose(H0), hc, sapien.Pose())
for f in (hd.set_drive_property_x, hd.set_drive_property_y, hd.set_drive_property_z): f(KP, KV, FMAX)
hd.set_drive_property_slerp(KR, 2 * np.sqrt(KR * 0.05), TMAX)
ge, gc = box(scene, GRIND_STONE, H0 - [0, 0, ARM['hand'][2] + GRIND_STONE[2] + 0.001], mat(MU), RHO)
rel = he.pose.inv() * ge.pose
gd = scene.create_drive(hc, rel, gc, sapien.Pose())
for f in (gd.set_drive_property_x, gd.set_drive_property_y, gd.set_drive_property_z): f(1e6, 2000.0, 3.4e38)
gd.set_drive_property_slerp(1e4, 2.0, 3.4e38); gd.set_drive_target(sapien.Pose())
mg = (0.5 + gc.mass) * 9.81
z_contact = H0[2] - 0.004
t, Fn, slide, Fs = 0.0, [], 0.0, []
T_total = N_STROKES * 2 * STROKE / STROKE_V
t0 = time.perf_counter()
while t < T_total + 0.5:
    x, vx = stroke_x(max(0.0, t - 0.5)) if t >= 0.5 else (SLAB_POS[0], 0.0)
    hd.set_drive_target(sapien.Pose([x - H0[0], 0.0, z_contact - PRESS_F / KP - H0[2] + mg / KP]))
    hd.set_drive_velocity_target([vx, 0, 0], [0, 0, 0])
    px.step(); t += DT
    f = 0.0
    for cc in px.get_contacts():
        if {b.entity for b in cc.bodies} == {ge, slab_e}:
            for p in cc.points: f += abs(float(np.dot(p.impulse, p.normal))) / DT
    if 0.3 <= t < 0.5: Fs.append(f)       # 미끄러지기 전(정지)
    if t >= 0.5:
        Fn.append(f)
        slide += np.linalg.norm(np.array(gc.linear_velocity)[:2]) * DT
wall = time.perf_counter() - t0
Fn = np.array(Fn)
row = dict(dt=DT, strokes=N_STROKES, sim_s=T_total, wall_s=wall, rtf=(T_total + 0.5) / wall, ms_per_stroke=wall / N_STROKES * 1e3,
           Fn_static=float(np.mean(Fs)), Fn_mean=float(Fn.mean()), Fn_std=float(Fn.std()), Fn_err=float(Fn.mean() / PRESS_F - 1), slide_m=slide, slide_cmd_m=N_STROKES * 2 * STROKE,
           slide_err=slide / (N_STROKES * 2 * STROKE) - 1, frac_steps_no_contact=float((Fn <= 0).mean()), nan=bool(np.isnan(ge.pose.p).any()))
row['ok'] = bool(abs(row['Fn_err']) <= 0.15 and abs(row['slide_err']) <= 0.10 and not row['nan'])
save(f'q12_press_{DT}', [row], criteria='Fn mean within 15%, slide within 10%')
