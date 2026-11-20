"""A↔B 계약 v0(I02, ARCHITECTURE 7.1절). 고정 배치 이진 배열, 머리에 계약 버전. 물체 ID·전역 좌표·재료 이름은 어떤 필드에도 없다."""
import numpy as np
from . import body_spec as bs

VERSION = 0
SENSE = np.dtype([
    ('version', '<u2'), ('tick', '<i8'), ('frame_tick', '<i8'),         # 시각 프레임 영상은 공유 메모리 칸(개체 번호)에 있고 여기에는 그 시각만
    ('torso_vel', '<f4', 3), ('posture', '<u1'),                          # 몸 기준 vx vy, 회전 속도. 자세 0 = 서기
    ('shoulder_q', '<f4', (2, 4)), ('elbow', '<f4', 2), ('wrist_q', '<f4', (2, 4)),
    ('hand_pos', '<f4', (2, 3)), ('hand_q', '<f4', (2, 4)), ('hand_vel', '<f4', (2, 3)),   # 몸통 기준
    ('grip', '<u1', 2), ('saturated', '<u1', 2), ('grip_force', '<f4', (2, 3)), ('grip_torque', '<f4', (2, 3)),   # 쥐기 반력: 손 기준
    ('touch', '<f4', (bs.TOUCH_CELLS, 3)),                                # 칸마다 법선 압력 Pa, 접선 힘 N, 표면 온도 K
    ('audio', '<f4', (2, 160)),                                           # 두 귀 16 kHz 10 ms
    ('smell', '<f4', 4), ('smoke', '<f4'), ('oxygen', '<f4'), ('eaten', '<f4', 4), ('taste', '<f4', 4), ('air_temp', '<f4'),
])
CMD = np.dtype([
    ('version', '<u2'), ('tick', '<i8'), ('torso', '<f4', 3), ('hand_x', '<f4', (2, 3)), ('hand_q', '<f4', (2, 4)), ('hand_v', '<f4', (2, 3)),
    ('stiff', '<f4', 2), ('ff', '<f4', (2, 3)), ('grip', '<i1', 2), ('wrap', '<f4', 5), ('eat', '<u1'), ('voice', '<f4', 160),
])
FORBIDDEN = ('id', 'object', 'material', 'world', 'global')   # 정답 누출 검사가 보는 이름 조각
AMBIENT_K = 293.15


def pack_cmd(row31, grips, tick, voice=None):
    c = np.zeros((), CMD); c['version'] = VERSION; c['tick'] = tick
    c['torso'] = row31[0:3]; c['hand_x'] = row31[3:9].reshape(2, 3); c['hand_q'] = row31[9:17].reshape(2, 4); c['hand_v'] = row31[17:23].reshape(2, 3)
    c['stiff'] = row31[23:25]; c['ff'] = row31[25:31].reshape(2, 3); c['grip'] = grips
    if voice is not None: c['voice'] = voice
    return c.tobytes()


def zero_row():
    r = np.zeros(31, np.float32); r[9] = r[13] = 1.0; return r


_OFF = {k: v[1] for k, v in CMD.fields.items()}
_F0 = _OFF['torso']                                   # torso…ff는 이어진 float 31개
# 31개 범위: 몸통 속도 |v| ≤ 10 m/s, 회전 ≤ 10 rad/s, 손 목표 |x| ≤ 1.5 m, q 성분 ≤ 2, 손 속도 ≤ 20 m/s, 강성 0~1, 앞먹임 ≤ 1000 N
_HI = np.array([10, 10, 10] + [1.5] * 6 + [2] * 8 + [20] * 6 + [1, 1] + [1000] * 6, np.float32)
_LO = -_HI.copy(); _LO[23:25] = 0


def unpack_cmd(b, expect_tick):
    """B 명령을 검사한다. 비정상이면 (영 명령, 쥐기 유지, 이유)를 돌려준다(7.1절)."""
    if len(b) != CMD.itemsize: return zero_row(), (0, 0), 'size'
    if int.from_bytes(b[0:2], 'little') != VERSION: return zero_row(), (0, 0), 'version'
    if int.from_bytes(b[2:10], 'little', signed=True) != expect_tick: return zero_row(), (0, 0), 'tick'
    f = np.frombuffer(b, '<f4', 31, _F0)
    rest = np.frombuffer(b, '<f4', 5, _OFF['wrap']); voice = np.frombuffer(b, '<f4', 160, _OFF['voice'])
    if not (np.isfinite(f).all() and np.isfinite(rest).all() and np.isfinite(voice).all()): return zero_row(), (0, 0), 'nonfinite'
    g = (int.from_bytes(b[_OFF['grip']:_OFF['grip'] + 1], 'little', signed=True), int.from_bytes(b[_OFF['grip'] + 1:_OFF['grip'] + 2], 'little', signed=True))
    qn = np.einsum('ij,ij->i', f[9:17].reshape(2, 4), f[9:17].reshape(2, 4))
    if ((f < _LO) | (f > _HI)).any() or (qn < 0.25).any() or (qn > 4).any() or g[0] not in (0, 1, 2) or g[1] not in (0, 1, 2) \
            or b[_OFF['eat']] > 1 or np.abs(voice).max() > 2e4:
        return zero_row(), (0, 0), 'range'
    return f.copy(), g, None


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


def build_senses(world, tick, frame_tick, out=None):
    """모든 개체의 S_k. 고유감각은 코어가 몸통·손 기준으로 계산한다(Python 벡터 연산은 제어 틱 예산을 넘었다)."""
    n = len(world.agents)
    if out is None: out = np.zeros(n, SENSE)
    X = world.core.proprio(); c = 0
    out['version'] = VERSION; out['tick'] = tick; out['frame_tick'] = frame_tick
    for name, m in PROPRIO:
        out[name] = X[:, c:c + m].reshape(out[name].shape); c += m
    if world.last_touch is not None:
        out['touch'][..., 0] = world.last_touch[..., 0] / AREAS; out['touch'][..., 1] = world.last_touch[..., 1]
    out['touch'][..., 2] = AMBIENT_K          # 모의: 열 모듈이 없다(5단계 EXP03)
    out['oxygen'] = 0.21; out['air_temp'] = AMBIENT_K   # 모의
    return out
