"""A↔B 계약 v0(I02, ARCHITECTURE 7.1절). 고정 배치 이진 배열, 머리에 계약 버전. 물체 ID·전역 좌표·재료 이름은 어떤 필드에도 없다."""
import numpy as np
from . import body_spec as bs
from ..c_chem.odor import SMELLS

VERSION = 8                                                          # 1: 몸과 물 감각 water(A102), 2: 몸 안 신호 body(B 생리), 3: 지금 고개 숙임 gaze, 4: 고개 좌우 gaze_yaw(A125), 5: 입 촉각 mouth_touch(A127), 6: body 8 → 10(숨참·잃은 피, A155), 7: body 11(어지러움, A160), 8: 명령 throw(던지기 놓기, A166)
def sense_dtype(spec='basic'):
    """감각 묶음 꼴. 사람 사양(B BD2)은 두 귀 32 kHz(320샘플), 촉각 가는 칸 384 × (법선 힘 N, 접선 힘 N, 온도 K, 진동 m/s), 손마다 근육 긴장(구동 힘 N, 손목 토크 N·m)을 더한다."""
    human = spec == 'human'
    i = [f[0] for f in _SENSE].index('smell')
    return np.dtype(_SENSE[:i] + [('audio', '<f4', (2, 320 if human else 160))] + _SENSE[i:] + ([('touch_fine', '<f4', (bs.TOUCH_FINE, 4)), ('tension', '<f4', (2, 2))] if human else []))


_SENSE = ([
    ('version', '<u2'), ('tick', '<i8'), ('frame_tick', '<i8'),         # 시각 프레임 영상은 공유 메모리 고리(프레임 번호 % 3, 개체 번호)에 있고 여기에는 그 시각만(−1 = 아직 없음)
    ('torso_vel', '<f4', 3), ('posture', '<u1'), ('gaze', '<f4'), ('gaze_yaw', '<f4'),   # 몸 기준 vx vy, 회전 속도. 자세 0 = 서기. 고개 숙임·좌우 rad(지연 뒤 명령을 목 속도 상한으로 따라간 실제 각도, A159)
    ('shoulder_q', '<f4', (2, 4)), ('elbow', '<f4', 2), ('wrist_q', '<f4', (2, 4)),
    ('hand_pos', '<f4', (2, 3)), ('hand_q', '<f4', (2, 4)), ('hand_vel', '<f4', (2, 3)),   # 몸통 기준
    ('grip', '<u1', 2), ('saturated', '<u1', 2), ('grip_force', '<f4', (2, 3)), ('grip_torque', '<f4', (2, 3)),   # 쥐기 반력: 손 기준
    ('touch', '<f4', (bs.TOUCH_CELLS, 3)),                                # 칸마다 법선 압력 Pa, 접선 힘 N, 표면 온도 K
    ('smell', '<f4', 4), ('smoke', '<f4'), ('oxygen', '<f4'), ('eaten', '<f4', 4), ('taste', '<f4', 4), ('air_temp', '<f4'),
    ('mouth_touch', '<f4', 3),                                            # 입 촉각(A127): 입술에 쥔 물체가 닿음(0·1), 닿은 것의 표면 온도 K(안 닿으면 공기), 이 틱에 문 이가 들어간 깊이 m
    ('water', '<f4', 2),                                                  # 발밑 수심(m), 수면 높이 − 눈 높이(m, 양수 = 눈이 물속. 마른 땅이면 땅 − 눈)
    ('body', '<f4', 11),                                                  # 몸 안: 배고픔, 목마름(0~1), 체온 K, 졸림(0~1), 피로, 아픔, 의식, 살아 있음, 숨참, 잃은 피, 어지러움(B 생리, 1초마다 바뀐다)
])                                                                        # touch 다음에 audio: 두 귀 10 ms(기본 16 kHz 160샘플)
SENSE = sense_dtype()
CMD = np.dtype([
    ('version', '<u2'), ('tick', '<i8'), ('torso', '<f4', 3), ('hand_x', '<f4', (2, 3)), ('hand_q', '<f4', (2, 4)), ('hand_v', '<f4', (2, 3)),
    ('stiff', '<f4', 2), ('ff', '<f4', (2, 3)), ('grip', '<i1', 2), ('wrap', '<f4', 5), ('eat', '<u1'), ('voice', '<f4', 160),
    ('gaze', '<f4'),                                                     # 고개 숙임(rad, + 아래, −0.6~1.2). 눈 카메라가 몸통 y축 둘레로 숙는다(A62)
    ('posture', '<u1'),                                                  # 자세 0 = 서기, 1 = 쪼그리기(M9, A69), 2 = 눕기(B BD7, 계약 v2)
    ('gaze_yaw', '<f4'),                                                 # 고개 좌우(rad, + 왼쪽, ±1.3). 몸통은 그대로 두고 눈·귀가 몸통 z축 둘레로 돈 뒤 숙는다(A125)
    ('throw', '<f4', 4),                                                 # 던지기 놓기(A166): 손 + 1(0이면 없음), 놓는 속도 3(몸통 기준, m/s). 그 손이 쥔 물체를 놓으며 속도를 준다(world.throw)
])
GAZE = (-0.6, 1.2)
NECK_W = 13.6                                                        # 고개(숙임·좌우) 각속도 상한 rad/s = 780°/s: 힘껏 고개를 돌린 최대 속도의 중앙값(20명, 서치 코일, A159). 명령 각도를 이 속도로 따라간다
GAZE_YAW = (-1.3, 1.3)                                               # 사람 목 돌리기 좌우 합 155~162°(젊은 성인)보다 조금 좁게(A125)
FORBIDDEN = ('id', 'object', 'material', 'world', 'global')   # 정답 누출 검사가 보는 이름 조각
AMBIENT_K = 293.15


def pack_cmd(row31, grips, tick, voice=None, wrap=None, gaze=0.0, posture=0, eat=0, gaze_yaw=0.0, throw=None):
    c = np.zeros((), CMD); c['version'] = VERSION; c['tick'] = tick
    c['torso'] = row31[0:3]; c['hand_x'] = row31[3:9].reshape(2, 3); c['hand_q'] = row31[9:17].reshape(2, 4); c['hand_v'] = row31[17:23].reshape(2, 3)
    c['stiff'] = row31[23:25]; c['ff'] = row31[25:31].reshape(2, 3); c['grip'] = grips
    if voice is not None: c['voice'] = voice
    if wrap is not None: c['wrap'] = wrap
    if throw is not None: c['throw'] = throw
    c['gaze'] = gaze; c['posture'] = posture; c['eat'] = eat; c['gaze_yaw'] = gaze_yaw
    return c.tobytes()


def zero_row():
    r = np.zeros(31, np.float32); r[9] = r[13] = 1.0; return r


_OFF = {k: v[1] for k, v in CMD.fields.items()}
_F0 = _OFF['torso']                                   # torso…ff는 이어진 float 31개
# 31개 범위: 몸통 속도 |v| ≤ 10 m/s, 회전 ≤ 10 rad/s, 손 목표 |x| ≤ 1.5 m, q 성분 ≤ 2, 손 속도 ≤ 20 m/s, 강성 0~1, 앞먹임 ≤ 1000 N
_HI = np.array([10, 10, 10] + [1.5] * 6 + [2] * 8 + [20] * 6 + [1, 1] + [1000] * 6, np.float32)
_LO = -_HI.copy(); _LO[23:25] = 0


def unpack_cmds(bs_, expect_tick):
    """B 명령 n개를 한꺼번에 검사한다(제어 틱마다 개체 수만큼 부르면 느리다). 비정상 명령은 (영 명령, 쥐기 유지)로 바꾼다(7.1절).
    (rows (n, 31), grips (n, 2), wraps, voices (n, 160), reasons). 고개 숙임은 unpack_gaze: 감기는 감은 수 ≥ 1이고 범위 안일 때만, reasons는 통과면 None."""
    n = len(bs_); rows = np.tile(zero_row(), (n, 1)); grips = np.zeros((n, 2), int); voices = np.zeros((n, 160), np.float32); wraps = [None] * n
    if isinstance(bs_, np.ndarray):                    # 공유 메모리 칸(CMD 구조체 배열)
        why = [None] * n; keep = list(range(n)); buf = np.ascontiguousarray(bs_).tobytes()
    else:
        why = ['size' if len(b) != CMD.itemsize else None for b in bs_]; keep = [i for i in range(n) if why[i] is None]
        if not keep: return rows, grips, wraps, voices, why
        buf = b''.join(bs_[i] for i in keep)
    c = np.frombuffer(buf, CMD); m = len(keep)
    f = np.ndarray((m, 31), '<f4', buf, _F0, (CMD.itemsize, 4))
    v = c['voice']; wr = c['wrap']; g = c['grip'].astype(int)
    qn = np.einsum('mij,mij->mi', f[:, 9:17].reshape(m, 2, 4), f[:, 9:17].reshape(m, 2, 4))
    fin = np.isfinite(f).all(1) & np.isfinite(wr).all(1) & np.isfinite(v).all(1)
    with np.errstate(invalid='ignore'):
        bad = ((f < _LO) | (f > _HI)).any(1) | ((qn < 0.25) | (qn > 4)).any(1) | ((g < 0) | (g > 2)).any(1) | (c['eat'] > 1) | (np.abs(v).max(1) > 2e4) | ~np.isfinite(c['gaze']) | (c['gaze'] < GAZE[0]) | (c['gaze'] > GAZE[1]) | ~np.isfinite(c['gaze_yaw']) | (np.abs(c['gaze_yaw']) > GAZE_YAW[1]) | (c['posture'] > 2)
    for j, i in enumerate(keep):
        why[i] = 'version' if c['version'][j] != VERSION else 'tick' if c['tick'][j] != expect_tick else 'nonfinite' if not fin[j] else 'range' if bad[j] else None
        if why[i] is not None: continue
        rows[i] = f[j]; grips[i] = g[j]; voices[i] = v[j]
        w = wr[j].astype(float)
        if np.abs(w[:3]).max() <= 1.5 and 1 <= w[3] <= 20 and 0 <= w[4] <= 1000: wraps[i] = w
    return rows, grips, wraps, voices, why


def unpack_gaze(c):
    """검사를 통과한 명령 배열(CMD)의 고개 숙임(rad). 비정상 값은 0."""
    g = np.asarray(c['gaze'], float)
    return np.where(np.isfinite(g), np.clip(g, *GAZE), 0.0)


def unpack_gaze_yaw(c):
    """검사를 통과한 명령 배열(CMD)의 고개 좌우(rad). 비정상 값은 0."""
    g = np.asarray(c['gaze_yaw'], float)
    return np.where(np.isfinite(g), np.clip(g, *GAZE_YAW), 0.0)


def unpack_eat(c):
    """검사를 통과한 명령 배열의 먹기(0/1). 지금은 마시기만 한다(A102)."""
    return np.asarray(c['eat'], int) > 0


def unpack_posture(c):
    """검사를 통과한 명령 배열의 자세(0 서기, 1 쪼그리기, 2 눕기)."""
    return np.minimum(np.asarray(c['posture'], int), 2)


def unpack_throw(c):
    """검사를 통과한 명령 배열의 던지기 (n, 4): 손 + 1(0이면 없음), 몸통 기준 속도. 손이 0~2 밖이거나 속도가 비정상(유한하지 않거나 50 m/s 넘음)이면 없음."""
    t = np.asarray(c['throw'], float).reshape(-1, 4).copy(); h = np.rint(t[:, 0])
    ok = np.isfinite(t).all(1) & (h >= 1) & (h <= 2) & (np.linalg.norm(np.nan_to_num(t[:, 1:]), axis=1) <= 50)
    t[~ok] = 0.0; t[:, 0] = np.where(ok, h, 0); return t


def unpack_cmd(b, expect_tick):
    """명령 하나를 검사한다: (row, 쥐기, 이유)."""
    rows, grips, _, _, why = unpack_cmds([b], expect_tick)
    return rows[0], tuple(int(x) for x in grips[0]), why[0]


def unpack_extra(b):
    """검사를 통과한 명령의 감기(손 기준 점 3, 감은 수, 당기는 힘)와 발성 파형(160, Pa). 감기는 감은 수 ≥ 1일 때만 낸다."""
    _, _, wraps, voices, _ = unpack_cmds([b], int.from_bytes(b[2:10], 'little', signed=True))
    return wraps[0], voices[0]


# ---- 감각 묶음 조립(A 쪽) ----
def qmul(a, b):
    w1, x1, y1, z1 = np.moveaxis(a, -1, 0); w2, x2, y2, z2 = np.moveaxis(b, -1, 0)
    return np.stack([w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2, w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2, w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2, w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2], -1)


def qconj(q):
    return q * np.array([1, -1, -1, -1])


def qrot(q, v):
    """v를 q로 돌린다(마지막 축: q 4, v 3)."""
    u = q[..., 1:]; w = q[..., :1]
    t = 2 * np.cross(u, v)
    return v + w * t + np.cross(u, t)


def cell_areas():
    T, U, Fo, H = bs.TORSO, bs.UPPER, bs.FORE, bs.HAND
    cap = lambda h, r: 2 * np.pi * r * 2 * h + 4 * np.pi * r * r
    a = np.zeros(bs.TOUCH_CELLS)
    a[0:16] = cap(T['half_len'], T['radius']) / 16
    a[16:32] = cap(U['length'] / 2 - U['radius'], U['radius']) / 8; a[32:48] = cap(Fo['length'] / 2 - Fo['radius'], Fo['radius']) / 8
    hx, hy, hz = H['half']; face = [4 * hy * hz, 4 * hy * hz, 4 * hx * hz, 4 * hx * hz, 4 * hx * hy, 4 * hx * hy]
    for base in (48, 72):
        for f in range(6): a[base + 4 * f: base + 4 * f + 4] = face[f] / 4
    return a


AREAS = cell_areas()


PROPRIO = [('torso_vel', 3), ('shoulder_q', 8), ('elbow', 2), ('wrist_q', 8), ('hand_pos', 6), ('hand_q', 8), ('hand_vel', 6),
           ('grip', 2), ('grip_force', 6), ('grip_torque', 6), ('saturated', 2)]   # 코어 proprio() 열 순서


def _rows(n, **arrays):
    """개체별 배열의 첫 축이 지금 사람 수인가(A158). 아직 없는 것(None·빈 배열)은 넘긴다. 다르면 넓혀 복사하거나 조용히 0으로 두지 않고 멈춘다."""
    bad = {k: len(v) for k, v in arrays.items() if v is not None and len(v) and len(v) != n}
    if bad: raise ValueError(f'per-agent arrays out of step with {n} agents: {bad}')


def build_senses(world, tick, frame_tick, out=None):
    """모든 개체의 S_k. 고유감각은 코어가 몸통·손 기준으로 계산한다(Python 벡터 연산은 제어 틱 예산을 넘었다)."""
    n = len(world.agents); bw = world.bodywater
    _rows(n, gaze=world.gaze, gaze_yaw=world.gaze_yaw, body=world.physio.sig, water=bw.depth, eye=bw.eye, eaten=bw.eaten, taste=bw.taste, mouth_obj=bw.mouth_obj, mouth_depth=bw.mouth_depth,
          touch=world.last_touch, touch_fine=world.last_touch_fine, tension=world.last_tension, audio=world.acoustics.out, out=out)
    if out is None: out = np.zeros(n, SENSE)
    X = world.core.proprio(); c = 0
    out['version'] = VERSION; out['tick'] = tick; out['frame_tick'] = frame_tick
    for name, m in PROPRIO:
        out[name] = X[:, c:c + m].reshape(out[name].shape); c += m
    out['posture'] = [2 if world.lying(k) else int(world.core.squat_depth(k) > 0) for k in range(n)] if world.posture.any() or world.squatting else 0
    out['gaze'] = world.gaze; out['gaze_yaw'] = world.gaze_yaw
    if len(bw.depth): out['eaten'] = bw.eaten; out['taste'] = bw.taste; out['water'][:, 0] = bw.depth; out['water'][:, 1] = bw.eye
    if len(world.physio.sig): out['body'] = world.physio.sig
    air = world.air
    if not hasattr(world, '_torso_ids'): world._torso_ids = np.array([a['torso'] for a in world.agents], np.uint32)
    Xt = world.core.poses64(world._torso_ids)[:, :3]
    hi = np.array(air.shape) - 1
    I = np.clip(np.floor((Xt - air.o) / air.cell).astype(int), 0, hi); J = np.clip(np.floor((Xt + [0, 0, bs.EYE_Z - bs.TORSO['z'] - 0.05] - air.o) / air.cell).astype(int), 0, hi)
    out['air_temp'] = air.T[I[:, 0], I[:, 1], I[:, 2]]; mo = bw.mouth_obj if len(bw.mouth_obj) else np.full(n, -1)
    out['mouth_touch'][:, 0] = mo >= 0; out['mouth_touch'][:, 1] = [world.heat.T_surface(int(o)) if o >= 0 and int(o) in world.heat.bodies else out['air_temp'][i] for i, o in enumerate(mo)]
    if len(bw.mouth_depth): out['mouth_touch'][:, 2] = bw.mouth_depth
    out['oxygen'] = 0.21 * air.f['O2'][J[:, 0], J[:, 1], J[:, 2]] / (air.O2_REF * air.V)
    out['smoke'] = air.f['smoke'][J[:, 0], J[:, 1], J[:, 2]] / air.V
    out['smell'] = np.stack([air.f[s][J[:, 0], J[:, 1], J[:, 2]] for s in SMELLS], -1) / air.V   # 냄새 넷 kg/m³(A117)
    if world.last_touch is not None:
        t = world.last_touch; out['touch'][..., 0] = t[..., 0] / AREAS; out['touch'][..., 1] = t[..., 1]
        # 닿은 칸은 닿은 표면 온도(법선 힘 가중, 열 모듈이 코어에 넣는다), 닿지 않은 칸은 공기 온도
        out['touch'][..., 2] = np.where(t[..., 0] > 1e-6, t[..., 2] / np.maximum(t[..., 0], 1e-12), out['air_temp'][:, None])
    else:
        out['touch'][..., 2] = out['air_temp'][:, None]
    if world.acoustics.out is not None and world.acoustics.out.shape == out['audio'].shape: out['audio'] = world.acoustics.out   # 두 귀 10 ms(A04, 사양의 표본화)
    if 'touch_fine' in out.dtype.names and world.last_touch_fine is not None:      # 사람 사양: 가는 칸(압력은 B가 넓이로 나눈다), 근육 긴장
        out['touch_fine'] = world.last_touch_fine; out['tension'] = world.last_tension
        f = out['touch_fine']; f[..., 2] = np.where(f[..., 0] > 1e-6, f[..., 2] / np.maximum(f[..., 0], 1e-12), out['air_temp'][:, None])
    heat = world.heat.bodies
    for k in range(n):                                    # 쥔 물체는 손과 부딪치지 않는다(A27): 손바닥 칸(손 −z 면 4칸)에 그 겉 온도를 준다
        for h in range(2):
            if not X[k, 41 + h]: continue                 # 고유감각의 '쥠' 열(PROPRIO 순서)
            b = int(world.core.gripped(k, h))
            if b >= 0 and world.body_obj.get(b) in heat:
                from ..o_optics.scene import quat_mat
                X_h = world.core.poses64(np.array([world.agents[k]['hand'][h]], np.uint32))[0]
                palm = X_h[:3] + quat_mat(np.asarray(X_h[None, 3:7], float))[0] @ [0, 0, -bs.HAND['half'][2]]
                Tp = world.heat.T_near(world.body_obj[b], palm)   # 손바닥 가운데 둘레 온도: 멀리 있는 마찰 자리(날)는 느끼지 않는다(A128)
                base = 48 + 24 * h + 4 * 4; out['touch'][k, base:base + 4, 2] = Tp
                if 'touch_fine' in out.dtype.names: out['touch_fine'][k, 288 + 2 * (base - 48):288 + 2 * (base - 44), 2] = Tp
    return out
