"""세계 조립과 틱 스케줄러(ARCHITECTURE 2절). 분야 사이를 잇는 코드는 여기와 사건 배열뿐이다."""
import pickle
import numpy as np
from .. import _core
from . import terrain
from .clock import Clock, PERIODS, DT
from ..m_matter.geometry import GeometryStore, mesh_mass_props, box_props, capsule_props, hull_mesh
from ..m_matter.ledger import Ledger, LedgerError
from ..m_matter import materials
from ..k_mech import agents as ka
from ..i_interface import body_spec as bs

SNAPSHOT_VERSION = 1
SMALL = 0.10          # 최소 치수가 이보다 작은 몸체는 LinearCast(EM 3.8 1d, 12절 11)


class StopRule(RuntimeError):
    """정지 규칙 위반(6.2절): NaN·무한·음수 재고."""


def box_mesh(half):
    import trimesh
    m = trimesh.creation.box(extents=2 * np.asarray(half, float))
    return m.vertices, m.faces


def terrain_truth(core, body, xs):
    """Jolt 충돌 형상의 삼각형(양자화된 표본, 몸체 회전 포함)을 세계 좌표로 옮긴 것이 지형의 진실이다. 높이 격자는 그 꼭짓점에서 읽는다.
    높이장 몸체는 단정밀도 90° 회전이라 원래 표본과 최대 약 9 µm 다르다(J-8)."""
    from ..o_optics.scene import quat_mat
    X = core.poses64(np.array([body], np.uint32))[0]
    T = (core.triangles(body).astype(float) @ quat_mat(X[None, 3:7])[0].T + X[:3]).astype(np.float32)
    V = T.reshape(-1, 3); cell = xs[1] - xs[0]
    i = np.rint((V[:, 0] - xs[0]) / cell).astype(int); j = np.rint((V[:, 1] - xs[0]) / cell).astype(int)
    H = np.zeros((len(xs), len(xs)), np.float32); H[j, i] = V[:, 2]
    return T, H


class World:
    def __init__(self, seed=0, threads=8, max_bodies=16384, hull_radius=0.0, linear_cast=True, _core_world=None):
        self.seed, self.threads, self.hull_radius, self.linear_cast_small = seed, threads, hull_radius, linear_cast
        self.clock = Clock(); self.ledger = Ledger(); self.geom = GeometryStore()
        self.objects = {}            # 물체 id -> dict(body, kind, material)
        self.body_obj = {}
        self.agents = []             # 개체마다 몸체 id dict
        self.periodic = []           # (주기 틱, 함수(tick)) — 필드 갱신 자리
        self.on_frame = []           # 함수(tick): 시각 경계(16틱)
        self.events = dict(start=[], end=[], release=[])
        self.last_touch = None; self.last_sat = None; self.fwork = {}
        self.rng = np.random.default_rng(seed)
        self.inputs = []             # 외부 입력 기록(관찰자 찌르기): (틱, 몸체, 충격량, 점). 재생할 수 있다
        self.pending = []
        if _core_world is not None:
            self.core = _core_world; return
        self.core = _core.World(DT, threads, max_bodies)
        self.core.set_params(bs.DRIVE)
        xs, H0 = terrain.generate(seed)
        soil = materials.get('soil')
        self.terrain_body = self.core.add_body(ka.HF, np.concatenate([[terrain.N, xs[1] - xs[0]], H0.ravel()]).astype(np.float32), np.zeros(3), np.array([1, 0, 0, 0], np.float32),
                                               ka.STATIC, ka.L_STATIC, soil['friction'], 0.0, soil['rolling'], 0.0, np.zeros(9, np.float32), False, False, -1, False)
        self.terrain_tris, self.H = terrain_truth(self.core, self.terrain_body, xs)   # 충돌·시각·수문이 읽는 단 하나의 지형
        self.ledger.open(('external', 'world'))

    # ---- 물체 ----
    def add_object(self, material, kind, size, pos, q=(1, 0, 0, 0), sleep_allowed=True, active=True):
        """kind: 'hull'(점 구름), 'box'(반치수), 'capsule'(반길이, 반지름; 축 = 로컬 z). 질량·관성은 정확한 형상에서(A1)."""
        mat = materials.get(material); rho = mat['density']; obj = len(self.objects)
        if kind == 'hull':
            hm = hull_mesh(size); V, F = hm.vertices, hm.faces; m, com, I = mesh_mass_props(V, F, rho)
            params = np.concatenate([[self.hull_radius], np.asarray(V, np.float32).ravel()]); jk = ka.HULL; mind = float(np.ptp(V, 0).min())
            self.geom.add(obj, material, V, F)
        elif kind == 'box':
            V, F = box_mesh(size); m, com, I = box_props(size, rho)
            params = [*size, min(0.002, 0.5 * min(size))]; jk = ka.BOX; mind = 2 * min(size)
            self.geom.add(obj, material, V, F)
        elif kind == 'sphere':
            r = float(size); m = rho * 4 / 3 * np.pi * r ** 3; com = np.zeros(3); I = np.eye(3) * 0.4 * m * r * r
            params = [r]; jk = ka.SPHERE; mind = 2 * r
            self.geom.parts[obj] = dict(material=material, primitive=('sphere', r), rev=0)
        elif kind == 'capsule':
            h, r = size; m = rho * (np.pi * r * r * 2 * h + 4 / 3 * np.pi * r ** 3); _, com, I = capsule_props(h, r, m)
            params = [h, r]; jk = ka.CAPSULE; mind = 2 * r
            self.geom.parts[obj] = dict(material=material, primitive=('capsule', h, r), rev=0)
        else:
            raise ValueError(kind)
        lc = self.linear_cast_small and mind < SMALL
        b = self.core.add_body(jk, np.asarray(params, np.float32), np.asarray(pos, float), np.asarray(q, np.float32), ka.DYNAMIC, ka.L_MOVING,
                               mat['friction'], mat['restitution'], mat['rolling'], float(m), np.asarray(I, np.float32), sleep_allowed, lc, obj, active)
        self.objects[obj] = dict(body=b, kind=kind, material=material); self.body_obj[b] = obj
        self.ledger.open(('object', obj), float(m))
        return obj

    def add_agent(self, x, y, yaw):
        k, ids = ka.add_agent(self.core, x, y, yaw, terrain.height_at(self.H, x, y))
        self.agents.append(ids); return k

    def poke(self, body, J, point, tick=None):
        """힘 기반 조작(I03): 다음 제어 틱 시작에 충격량을 건다. 상한은 호출한 쪽(관찰자)이 건다."""
        self.pending.append((self.clock.tick if tick is None else tick, int(body), np.asarray(J, np.float32), np.asarray(point, float)))

    # ---- 진행 ----
    def control_tick(self, commands=None):
        """한 제어 틱(5 스텝). 시각 경계(16틱)에서 나눠 돌려 프레임 시각이 정확하다."""
        if commands is not None: self.core.set_commands(np.asarray(commands, np.float32))
        due = [p for p in self.pending if p[0] <= self.clock.tick]; self.pending = [p for p in self.pending if p[0] > self.clock.tick]
        for _, b, J, P in due:
            self.core.add_impulse(b, J, P); self.inputs.append((self.clock.tick, b, J, P))
        n = PERIODS['control']; k0 = self.clock.tick
        cuts = sorted(set(self.clock.boundaries(n, PERIODS['frame']) + [k0 + n]))
        touch = None; steps = 0; self.fwork = {}
        for e in self.events.values(): e.clear()
        for cut in cuts:
            m = cut - self.clock.tick
            r = self.core.advance(m); self.clock.advance(m)
            for key in self.events:
                if len(r[key]): self.events[key].append(r[key])
            for bid, w in r['fwork']: self.fwork[int(bid)] = self.fwork.get(int(bid), 0.0) + w
            touch = r['touch'] * m if touch is None else touch + r['touch'] * m; steps += m
            self.last_sat = r['sat'] if self.last_sat is None or steps == m else np.maximum(self.last_sat, r['sat'])
            if cut % PERIODS['frame'] == 0:
                for f in self.on_frame: f(cut)
            for period, fn in self.periodic:
                if cut % period == 0: fn(cut)
        self.last_touch = touch / max(steps, 1)
        if self.clock.tick % PERIODS['ledger'] == 0: self.ledger.check_closed()

    def check_state(self, arrays=()):
        """정지 규칙(6.2절): 장부 재고와 주어진 배열에 NaN·무한·음수 재고가 있으면 멈춘다."""
        v = self.ledger.stocks()
        if not np.isfinite(v).all() or (v < 0).any(): raise StopRule('ledger stock NaN/inf/negative')
        for a in arrays:
            if not np.all(np.isfinite(a)): raise StopRule('state array NaN/inf')

    # ---- 저장·복원(5절): 제어 틱 경계에서만 ----
    def save(self):
        if self.clock.tick % PERIODS['control']: raise RuntimeError('save only at control tick boundary')
        py = dict(version=SNAPSHOT_VERSION, fingerprint=_core.FINGERPRINT, seed=self.seed, hull_radius=self.hull_radius, linear_cast=self.linear_cast_small,
                  tick=self.clock.tick, ledger=self.ledger.state(), geom=self.geom.parts, objects=self.objects, agents=self.agents,
                  terrain_body=self.terrain_body, H=self.H, rng=self.rng.bit_generator.state,
                  inputs=self.inputs, pending=self.pending)
        return pickle.dumps(dict(core=self.core.save(), py=py), protocol=5)

    @classmethod
    def restore(cls, blob, threads=8):
        d = pickle.loads(blob); py = d['py']
        if py['version'] != SNAPSHOT_VERSION: raise ValueError('snapshot version mismatch')
        w = cls(py['seed'], threads, hull_radius=py['hull_radius'], linear_cast=py['linear_cast'], _core_world=_core.World.restore(d['core'], threads))
        w.clock.tick = py['tick']; w.ledger.load(py['ledger']); w.geom.parts = py['geom']; w.objects = py['objects']; w.agents = py['agents']
        w.body_obj = {o['body']: k for k, o in w.objects.items()}; w.terrain_body = py['terrain_body']; w.H = py['H']
        w.terrain_tris = terrain_truth(w.core, w.terrain_body, np.linspace(-terrain.HALF, terrain.HALF, terrain.N))[0]
        w.rng.bit_generator.state = py['rng']; w.inputs = list(py['inputs']); w.pending = list(py['pending'])
        return w

    def state_hash(self):
        """비트 비교용: 모든 몸체의 배정밀도 자세·속도 + 장부."""
        import hashlib
        h = hashlib.sha256(self.core.poses64(np.array(self.core.ids(), np.uint32)).tobytes())
        h.update(self.ledger.v[:len(self.ledger.names)].tobytes()); h.update(str(self.clock.tick).encode())
        return h.hexdigest()
