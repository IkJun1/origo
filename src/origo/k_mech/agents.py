"""개체 몸(I05): 지형에 구속된 몸통 + 수동 관절 팔 + 손가락 없는 손. 코어 API로만 만든다."""
import numpy as np
from ..m_matter.geometry import box_props, capsule_props
from ..i_interface import body_spec as bs

BOX, SPHERE, CAPSULE, HULL, HF, COMPOUND = 0, 1, 2, 3, 4, 5
STATIC, DYNAMIC = 0, 2
L_STATIC, L_MOVING, L_AGENT = 0, 1, 2
C_FIXED, C_POINT, C_HINGE, C_BASE = 0, 1, 2, 3
I3 = np.eye(3, dtype=np.float32)


def yawq(a):
    return np.array([np.cos(a / 2), 0, 0, np.sin(a / 2)], np.float32)


def rot(q, v):
    w, x, y, z = q; R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)], [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)], [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])
    return R @ np.asarray(v, float)


def body(core, kind, params, pos, q, mass, inertia, mu=0.5, layer=L_AGENT, sleep=False):
    return core.add_body(kind, np.asarray(params, np.float32), np.asarray(pos, float), np.asarray(q, np.float32), DYNAMIC, layer, mu, 0.0, 0.0,
                         float(mass), np.asarray(inertia, np.float32), sleep, False, -1, True)


def add_agent(core, x, y, yaw, ground_z=0.0):
    """몸통 중심 (x, y, ground_z + 0.9), 바라보는 방향 yaw. 팔은 아래로 늘어뜨린 자세로 시작한다."""
    q = yawq(yaw); T, U, Fo, H = bs.TORSO, bs.UPPER, bs.FORE, bs.HAND
    c = np.array([x, y, ground_z + T['z']])
    torso = body(core, CAPSULE, [T['half_len'], T['radius']], c, q, T['mass'], capsule_props(T['half_len'], T['radius'], T['mass'])[2])
    base = core.add_constraint(C_BASE, torso, torso, np.asarray(c, np.float32))
    ids = dict(upper=[], fore=[], hand=[]); sh_local = []
    for side in (+1, -1):                     # 0 = 왼손(+y), 1 = 오른손(−y)
        sl = np.array([0, side * bs.SHOULDER['y'], bs.SHOULDER['z'] - T['z']]); sh_local.append(sl)
        sh = c + rot(q, sl); el = sh - [0, 0, U['length']]; wr = el - [0, 0, Fo['length']]
        hu, hf = U['length'] / 2 - U['radius'], Fo['length'] / 2 - Fo['radius']
        up = body(core, CAPSULE, [hu, U['radius']], sh - [0, 0, U['length'] / 2], q, U['mass'], capsule_props(hu, U['radius'], U['mass'])[2])
        fo = body(core, CAPSULE, [hf, Fo['radius']], el - [0, 0, Fo['length'] / 2], q, Fo['mass'], capsule_props(hf, Fo['radius'], Fo['mass'])[2])
        m, _, Ih = box_props(H['half'], 1.0); Ih = Ih * H['mass'] / m
        ha = body(core, BOX, [*H['half'], 0.002], wr - [0, 0, H['half'][2]], q, H['mass'], Ih)
        core.add_constraint(C_POINT, torso, up, sh.astype(np.float32))
        core.add_constraint(C_HINGE, up, fo, np.array([*el, *rot(q, [0, 1, 0]), -2.6, 0.0], np.float32))   # 팔꿈치: 앞으로만 굽힌다
        core.add_constraint(C_POINT, fo, ha, wr.astype(np.float32))
        ids['upper'].append(up); ids['fore'].append(fo); ids['hand'].append(ha)
    k_next = core.n_agents
    for b in [torso, *ids['upper'], *ids['fore'], *ids['hand']]: core.set_group(b, k_next)
    k = core.add_agent(torso, np.array(ids['upper'], np.uint32), np.array(ids['fore'], np.uint32), np.array(ids['hand'], np.uint32), base, np.array(sh_local, np.float32))
    return k, dict(torso=torso, **ids)
