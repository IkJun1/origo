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
BIRTH_DELAY_S = 60.0     # 보충(A135): 사체가 된 뒤 새 사람이 들어오기까지(어림, 연구 설정)
ARRIVE_CLEAR = 1.0       # 들어올 자리에서 사람 몸통까지, 물체 겉(경계 반지름)까지 떨어져야 하는 거리 m

SNAPSHOT_VERSION = 5
SMALL = 0.10          # 최소 치수가 이보다 작은 몸체는 LinearCast(EM 3.8 1d, 12절 11)
D9 = 0.02             # 조각 크기 하한(REQUIREMENTS D9): 가장 긴 치수가 이보다 작은 조각은 분진
THIN = 0.002          # 두께 하한: 가장 얇은 방향 두께가 이보다 작은 조각(깎인 비늘)도 분진(위임 결정 A35, 미검증)
SLOTS = 1 << 14
FRICTION_MIN = 0.005   # 제어 틱 마찰 일(J)이 이보다 작은 쌍은 열로 보지 않는다(0.5 W 미만: 감각에 닿는 온도 변화가 없다, D2)


class StopRule(RuntimeError):
    """정지 규칙 위반(6.2절): NaN·무한·음수 재고."""


def box_mesh(half):
    import trimesh
    m = trimesh.creation.box(extents=2 * np.asarray(half, float))
    return m.vertices, m.faces


def terrain_truth(core, body, xs, origin=(0.0, 0.0)):
    """Jolt 충돌 형상의 삼각형(양자화된 표본, 몸체 회전 포함)을 세계 좌표로 옮긴 것이 지형의 진실이다. 높이 격자는 그 꼭짓점에서 읽는다.
    높이장 몸체는 단정밀도 90° 회전이라 원래 표본과 최대 약 9 µm 다르다(J-8)."""
    from ..o_optics.scene import quat_mat
    X = core.poses64(np.array([body], np.uint32))[0]
    T = (core.triangles(body).astype(float) @ quat_mat(X[None, 3:7])[0].T + X[:3]).astype(np.float32)
    V = T.reshape(-1, 3); cell = xs[1] - xs[0]
    i = np.rint((V[:, 0] - origin[0] - xs[0]) / cell).astype(int); j = np.rint((V[:, 1] - origin[1] - xs[0]) / cell).astype(int)
    H = np.zeros((len(xs), len(xs)), np.float32); H[j, i] = V[:, 2]
    return T, H


class _Dummy:
    """복원 때 공기 격자의 모양만 만들려는 빈 세계(장부 계정은 이미 복원된 장부에 있다)."""
    def __init__(self):
        from ..m_matter.ledger import Ledger
        self.ledger = Ledger()


class World:
    def __init__(self, seed=0, threads=8, max_bodies=16384, hull_radius=0.0, linear_cast=True, air=None, heights=None, climate=None, detail_chunk=(0, 0), nature=False, physio_rate=1.0, birth=0, predators=0, head_turn=False, _core_world=None):
        """air: 공기 격자 인자(Air의 center, half, height, cell, wind). 기본은 원점 둘레 128 m × 32 m(P04 상세 영역).
        heights: 지형 높이 (257, 257)을 시드 대신 준다(시험 장면: 웅덩이·수로). climate: 날씨 생성기 인자(sky.CLIMATE를 덮어씀).
        detail_chunk: 상세 창(128 m)을 둘 청크 (i, j). 가운데 = (128 i, 128 j)(A75). nature: 상세 창이 처음 여는 청크에 자연물을 둔다(A96)."""
        self.seed, self.threads, self.hull_radius, self.linear_cast_small = seed, threads, hull_radius, linear_cast
        self.detail_chunk = tuple(int(c) for c in detail_chunk); self.origin = np.array([128.0 * self.detail_chunk[0], 128.0 * self.detail_chunk[1]])
        self.clock = Clock(); self.ledger = Ledger(); self.geom = GeometryStore()
        self.posture = np.zeros(0, int); self.gaze = np.zeros(0); self.gaze_yaw = np.zeros(0); self.head_turn = bool(head_turn);   # 고개 좌우 스위치(A144: 기본 꺼짐, 끄면 gaze_yaw 명령이 0으로 걸린다)
        self.torso_shape = []; self.squatting = False; self.frozen = {}; self.dormant = {}; self.side = {}   # 얼린 물체, 보관 청크, 곁 창(A76·A83·A84)   # 자세 명령(B), 개체별 쪼그린 몸통 캡슐(없으면 선 몸)
        self.objects = {}            # 물체 id -> dict(body, kind, material)
        self.body_obj = {}
        self.agents = []             # 개체마다 몸체 id dict
        self.people = []             # 사람마다(A135): dict(seat = C 칸, home = 처음 자리 (x, y, yaw), born·died 틱, parents, 사체 물체). 번호는 다시 쓰지 않는다
        self.person_of = []          # 개체 번호 → 사람 번호(개체 번호는 죽으면 당겨진다)
        self.birth = int(birth); self.birth_delay_s = BIRTH_DELAY_S; self.arrivals = []   # 태어나기 0 끔·1 보충(A135), 기다리는 도착 [(가장 이른 틱, 빈 자리의 앞 사람)]
        self.periodic = []           # (주기 틱, 함수(tick)) — 필드 갱신 자리
        self.on_frame = []           # 함수(tick): 시각 경계(16틱)
        self.events = dict(start=[], end=[], release=[], impact=[], pairs=[])
        self.last_touch = None; self.last_sat = None; self.fwork = {}; self.last_touch_fine = None; self.last_tension = None
        self.rng = np.random.default_rng(seed)
        self.inputs = []             # 외부 입력 기록(관찰자 찌르기): (틱, 몸체, 충격량, 점). 재생할 수 있다
        self.pending = []
        self.slot_obj = np.full(SLOTS, -1, np.int64); self.slot_cut = np.zeros(SLOTS); self.slot_pig = np.zeros(SLOTS, bool); self.slot_adh = np.zeros(SLOTS, bool); self.slot_wear = np.zeros(SLOTS); self.slot_abr = np.ones(SLOTS)   # 몸체 칸별 물체·절삭 강도·안료(벡터 거르기용)
        self.changed = set(); self.removed = set()   # 렌더에 보낼 새·바뀐 몸체, 지운 칸
        self.split_hooks = []        # 함수(부모 물체, 새 물체): 조각이 온도 등을 이어받는다
        self.t_mod = {}              # 모듈별 벽시계 시간(P08 타이머)
        self.bindings = {}           # 감기 결합: 묶음 번호 -> 정보(구속은 코어 스냅숏에 있다)
        self.sticks = {}             # 휘는 막대(S01): 번호 -> dict(objs, joints)
        from ..s_solids.fracture import Fracture
        from ..s_solids.cutting import Cutting
        self.fracture = Fracture(self); self.cutting = Cutting(self)
        from ..m_matter.marks import Marks
        from ..g_ecology.animals import Animals
        from ..s_solids.clay import Clay
        self.marks = Marks(self); self.animals = Animals(self); self.clay = Clay(self)
        from ..g_ecology.predators import Predators
        self.predators = Predators(self, predators)   # 포식자(A141, 기본 꺼짐)
        from ..c_chem.food import Food
        from ..t_thermal.phase import Phase
        from ..s_solids.wear import Wear
        from ..s_solids.dig import Dig
        from ..f_fluids.ice import IceSheet
        from ..c_chem.odor import Odor
        self.odor = Odor(self)                                               # 냄새를 공기 격자로(A117, 상태 없음)
        self.food = Food(self); self.phase = Phase(self); self.wear = Wear(self); self.dig = Dig(self); self.ice = IceSheet(self)
        from ..s_solids.bond import Bonds
        from .nature import Nature
        self.bonds = Bonds(self); self.nature = Nature(self)
        from ..t_thermal.heat import Heat
        from ..c_chem.fire import Fire
        self.heat = Heat(self); self.fire = Fire(self); self.recolor = set()
        from ..a_acoustics.acoustics import Acoustics
        self.acoustics = Acoustics(self); self.voice_in = None   # voice_in: (개체, 160) 이 제어 틱의 발성(B 명령)
        self.split_hooks += [self.heat.on_split, self.fire.on_split, lambda o, k: self.nature.on_split(o, k)]
        self.air_args = dict(air or {}); self.air_args.setdefault('center', (float(self.origin[0]), float(self.origin[1])))
        self.rate = float(physio_rate); hk = PERIODS['aggregate'] / self.rate      # 생활 시계 배율(A140): 한 시간 과정은 생활 한 시간 = 물리 3600/R 초마다
        if self.rate <= 0 or abs(hk - round(hk)) > 1e-9: raise ValueError(f'physio_rate must divide {PERIODS["aggregate"]} ticks, got {physio_rate!r}')
        self.HOUR = int(round(hk))
        self.periodic_core = [(PERIODS['water'], self._water_tick), (PERIODS['heat'], self._heat_tick), (PERIODS['air'], self._air_tick), (self.HOUR, self._hour_tick)]
        from .sky import Sky
        from ..g_ecology.plants import Plants
        self.climate = dict(climate or {}); self.sky = Sky(seed, self.climate, self.rate); self.plants = Plants(self); self._wx = {}
        if _core_world is not None:
            self.core = _core_world; return
        self.core = _core.World(DT, threads, max_bodies)
        self.core.set_params(bs.DRIVE)
        from .nature import stream_segments
        self.relief = bool(nature); self.streams = stream_segments(seed) if nature else None   # 자연 세계: 산맥(A98)과 물길(A96)
        xs, H0 = terrain.generate(seed, center=self.origin, streams=self.streams, relief=self.relief)
        if heights is not None: H0 = np.asarray(heights, np.float32).reshape(H0.shape)
        soil = materials.get('soil')
        self.terrain_body = self.core.add_body(ka.HF, np.concatenate([[terrain.N, xs[1] - xs[0]], H0.ravel()]).astype(np.float32), np.array([*self.origin, 0.0]), np.array([1, 0, 0, 0], np.float32),
                                               ka.STATIC, ka.L_STATIC, soil['friction'], 0.0, soil['rolling'], 0.0, np.zeros(9, np.float32), False, False, -1, False)
        self.terrain_tris, self.H = terrain_truth(self.core, self.terrain_body, xs, self.origin)   # 충돌·시각·수문이 읽는 단 하나의 지형
        self.ledger.open(('external', 'world'))
        from ..f_fluids.air import Air
        from ..f_fluids.water import Water
        self.air = Air(self, **self.air_args); self.water = Water(self)
        from ..f_fluids.wading import BodyWater
        self.bodywater = BodyWater(self)                                     # 개체 몸과 물: 물속 걷기·뜨기·마시기(A102)
        from ..b_body.physiology import Physiology, PERIOD as P_PHYSIO
        self.physio = Physiology(self, physio_rate); self.periodic_core.append((P_PHYSIO, self.physio.tick))   # 생리(B, ARCHITECTURE 15절)
        self.ledger.open(('external', 'atmosphere'))                 # 식물 탄소(CO2 − O2)가 오가는 바깥(G02)
        from .chunks import Chunks
        self.chunks = Chunks(self)                                    # 8 km 집계 청크(A73)
        self._set_weather(0)
        if nature: self.nature.enable()

    # ---- 한 시간 과정(날씨·해·식물, 6.3·6.4절): 상세와 빨리감기가 같은 함수를 부른다 ----
    def hour_wx(self, tick):
        """틱 tick에서 끝나는 한 시간의 날씨·해(Sky.hour). 같은 틱이면 같은 값이라 다시 계산하지 않게 둔다(저장하지 않는다)."""
        if tick not in self._wx:
            if len(self._wx) > 200: self._wx.clear()
            Hk = self.HOUR
            if tick % Hk: self._wx[tick] = self.sky.hour(tick)
            else:                                                     # 한 시간 경계: 앞으로 48시간을 한 번에(같은 값, 빠름)
                ts = np.arange(tick, tick + 48 * Hk, Hk); self._wx.update(zip(ts.tolist(), self.sky.hours(ts)))
        return self._wx[tick]

    def _set_weather(self, tick):
        """tick부터 한 시간의 비·잠재 증발량을 흙에 준다."""
        self.water.soil.weather(self.hour_wx(tick + self.HOUR))

    def _hour_tick(self, tick):
        import time
        t0 = time.perf_counter(); wx = self.hour_wx(tick); self.air.T_out = float(wx['T']); self.plants.hourly(tick, wx); self.food.hourly(wx); self.nature.renew(tick); self.predators.hourly(tick, wx); self.chunks.hourly(wx); self._dormant_hour(wx); self._set_weather(tick)
        self.t_mod['hour'] = self.t_mod.get('hour', 0.0) + time.perf_counter() - t0

    def fast_forward(self, hours):
        """빨리감기(P06, ARCHITECTURE 6.4절): 개체가 없을 때만. 상세 물리(강체·물 흐름·열·공기)는 멈추고, 한 시간 과정(흙 버킷, 날씨·해, 식물)만
        한 시간 경계마다 돈다. 시계는 경계로 건너뛴다(계산한 경계만큼만). 움직이는 물체·타는 불이 있으면 거부한다(얼릴 수 없다).
        shortcut: 빨리감기 동안 고인 물은 흐르지 않고(흙 버킷이 스밈·증발만 한다) 물체 온도는 그대로다(주변 온도로의 완화는 6단계)."""
        hours = Clock.check(hours)
        if self.agents: raise RuntimeError('fast_forward: agents present (P06 is for a world without agents)')
        act = [b for b in self.core.active_ids() if b in self.body_obj]
        if act: raise RuntimeError(f'fast_forward: {len(act)} bodies are awake')
        if any(b.flaming or b.glowing for b in self.fire.burn.values()): raise RuntimeError('fast_forward: fire burning')
        if self.clock.tick % PERIODS['control']: raise RuntimeError('fast_forward only at control tick boundary')
        Hk = self.HOUR; S = self.water.SOIL_TICKS; soil = self.water.soil
        for _ in range(hours):
            b = (self.clock.tick // Hk + 1) * Hk
            last = self.clock.tick // S * S                           # 흙은 마지막 1초 경계까지 돌았다
            if self.chunks.detail_here(): self.plants.wet_tick(); soil.step((b - last) * DT)   # 집계로 넘긴 청크의 상세 격자는 멈춘다(A74)
            self.core.skip_ticks(b - self.clock.tick); self.clock.tick = b
            self._hour_tick(b); self.air.relax(Hk * DT); self.air.flush(); self.phase.freeze(Hk * DT); self.ice.update()   # 공기 격자는 멈춰 있다: 한 시간 몫을 한 번에(A90), 창 공기는 바깥 공기로 바뀐다
            if [x for x in self.core.active_ids() if x in self.body_obj]: self._settle_woken()   # 한 시간 과정이 깨운 몸체(싹 튼 씨앗 옆 그릇 등)는 상세 물리로 잠재운다
        self.ledger.check_closed(); self.water.check(); self.air.check(); self.chunks.check(); self._check_dormant()

    def _water_tick(self, tick):
        import time
        t0 = time.perf_counter(); self.water.tick(tick)
        self.t_mod['water'] = self.t_mod.get('water', 0.0) + time.perf_counter() - t0

    def _heat_tick(self, tick):
        """열·불(100 ms): 불이 발화·반응·둘레 열흐름을 정하고, 열이 그 흐름과 마찰열로 온도를 푼다(강하게 결합된 고리를 한 주기에)."""
        import time
        t0 = time.perf_counter(); dt = PERIODS['heat'] * DT
        fl = self.fire.step(dt, self.heat); self.heat.step(dt, fl, self.fire.spot_flux)
        if self.clay.p: self.clay.heat_tick(dt)
        if self.bonds.joints: self.bonds.heat_tick()
        if self.food.st or self._has_food(): self.food.heat_tick(dt)
        self.phase.track()
        if self._has_melt(): self.phase.heat_tick()
        self.t_mod['heat_fire'] = self.t_mod.get('heat_fire', 0.0) + time.perf_counter() - t0

    def _air_tick(self, tick):
        import time
        t0 = time.perf_counter(); self.odor.emit(PERIODS['air'] * DT); self.air.step(PERIODS['air'] * DT); self.phase.condense(); self.phase.freeze(PERIODS['air'] * DT); self.ice.update()
        self.t_mod['air'] = self.t_mod.get('air', 0.0) + time.perf_counter() - t0

    def _has_food(self):
        """익을 수 있는 재료의 물체가 열 상태를 가졌는가(새 물체가 생길 때만 다시 본다)."""
        n = (len(self.objects), len(self.heat.bodies))
        if getattr(self, '_food_n', None) != n:
            self._food_n = n; self._food_any = any('cook' in materials.get(self.objects[o]['material']) or o in self.food.st for o in self.heat.bodies if o in self.objects)
        return self._food_any

    def _has_wear(self):
        n = len(self.objects)
        if getattr(self, '_wear_n', None) != n:
            self._wear_n = n; self._wear_any = any('wear' in materials.get(r['material']) for r in self.objects.values() if r['body'] is not None)
        return self._wear_any

    def _has_melt(self):
        n = len(self.heat.bodies)
        if getattr(self, '_melt_n', None) != n:
            self._melt_n = n; self._melt_any = any('melt' in materials.get(self.objects[o]['material']) for o in self.heat.bodies if o in self.objects)
        return self._melt_any

    def ash_account(self):
        k = ('ash',)
        if k not in self.ledger.index: self.ledger.open(k)
        return k

    # ---- 물체 ----
    def add_object(self, material, kind, size, pos, q=(1, 0, 0, 0), sleep_allowed=True, active=True, static=False, fund_from=None, water=0.0, grain=None, mass=None):
        """kind: 'hull'(점 구름), 'box'(반치수), 'capsule'(반길이, 반지름; 축 = 로컬 z). 질량·관성은 정확한 형상에서(A1).
        static: 움직이지 않는 물체(받침돌, 작업대). fund_from: 질량을 이 장부 계정에서 옮겨 온다(조각). 없으면 세계를 만들 때의 처음 재고다.
        water: 물체가 머금은 물(kg, 처음 재고. T02 증발은 이 계정에서 공기 증기로).
        grain: 결 방향(몸체 좌표 단위 벡터). 결이 있는 재료(물성 split_energy)에서 주지 않으면 형상의 가장 긴 주축(캡슐은 축).
        mass: 정적 물체의 장부 질량을 형상 × 밀도 대신 이 값으로(식물 줄기: 질량은 식물이 정한다)."""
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
        elif kind == 'compound':                             # 볼록 부품 점 구름 목록(겹치지 않게). 그릇·용기
            ms = [hull_mesh(P) for P in size]; off = np.cumsum([0] + [len(h.vertices) for h in ms])
            V = np.concatenate([h.vertices for h in ms]); F = np.concatenate([h.faces + o for h, o in zip(ms, off)]); m, com, I = mesh_mass_props(V, F, rho)
            params = [self.hull_radius, len(ms)] + [x for h in ms for x in [len(h.vertices), *np.asarray(h.vertices, np.float32).ravel()]]
            jk = ka.COMPOUND; mind = float(min(np.ptp(h.vertices, 0).min() for h in ms))
            self.geom.parts[obj] = dict(material=material, primitive=('compound', [(h.vertices, h.faces) for h in ms]), rev=0, Vh=V, Fh=F)   # 'V'가 없어 절단·파쇄 밖(shortcut). 열은 부품을 이은 메시 Vh·Fh
        else:
            raise ValueError(kind)
        lc = self.linear_cast_small and mind < SMALL and not static
        b = self.core.add_body(jk, np.asarray(params, np.float32), np.asarray(pos, float), np.asarray(q, np.float32), ka.STATIC if static else ka.DYNAMIC, ka.L_STATIC if static else ka.L_MOVING,
                               mat['friction'], mat['restitution'], mat['rolling'], float(m), np.asarray(I, np.float32), sleep_allowed, lc, obj, active and not static)
        self.objects[obj] = dict(body=b, kind=kind, material=material, static=static); self._index(obj)
        if 'split_energy' in mat:
            if grain is None:
                g = self.geom.get(obj)
                if 'V' in g: Vc = g['V'] - g['V'].mean(0); grain = np.linalg.eigh(Vc.T @ Vc)[1][:, -1]
                else: grain = [0.0, 0.0, 1.0]
            gv = np.asarray(grain, float); self.objects[obj]['grain'] = gv / np.linalg.norm(gv)
        if mass is not None:
            if not static: raise ValueError('mass override is for static objects only')
            m = float(mass)
        if fund_from is None: self.ledger.open(('object', obj), float(m))
        else: self.ledger.open(('object', obj)); self.ledger.transfer(fund_from, ('object', obj), float(m))
        if water: self.ledger.open(('water', obj), float(water))
        self.changed.add(b)
        return obj

    def _index(self, obj):
        o = self.objects[obj]; b = o['body']; self.body_obj[b] = obj; s = b & 0x7FFFFF
        self.slot_obj[s] = obj                                   # 절단 모형은 메시가 있는 물체만 다룬다(캡슐·구는 후보에서 뺀다)
        self.slot_cut[s] = materials.get(o['material']).get('cut_strength', 0.0) if 'V' in self.geom.parts.get(obj, {}) else 0.0
        self.slot_pig[s] = 'pigment' in materials.get(o['material']); self.slot_adh[s] = 'adhesive' in materials.get(o['material'])
        m_ = materials.get(o['material']); self.slot_wear[s] = m_.get('wear', 0.0) if 'V' in self.geom.parts.get(obj, {}) else 0.0; self.slot_abr[s] = m_.get('abrasive', 1.0)

    @property
    def dt(self): return float(self.core.dt)

    def agent_body_set(self):
        if getattr(self, '_agent_set_n', -1) != len(self.agents):
            self._agent_set = {b for a in self.agents for b in [a['torso'], *a['upper'], *a['fore'], *a['hand']]}; self._agent_set_n = len(self.agents)
        return self._agent_set

    def body_material(self, bid):
        """그 몸체 재료의 물성(정답, A 안에서만 쓴다). 지형은 흙, 개체 몸은 살."""
        obj = self.body_obj.get(bid)
        if obj is not None: return materials.get(self.objects[obj]['material'])
        if bid == self.terrain_body: return materials.get('soil')
        if bid in self.agent_body_set(): return materials.get('skin')
        return None

    def reduced_mass(self, a, b):
        """두 몸체의 환산 질량(장부 질량). 물체가 아닌 몸체(지형·개체 몸)와 정적 물체는 무한으로 본다."""
        inv = 0.0
        for x in (a, b):
            o = self.body_obj.get(x)
            if o is not None and not self.objects[o].get('static'): inv += 1.0 / self.ledger[('object', o)]
        return 1.0 / inv if inv > 0 else 0.0

    STICK_ZETA = 0.05                # 휘는 막대 마디의 감쇠비(나무 내부 감쇠 1~2%보다 크게: 마디 진동을 빨리 잠재운다, 어림)

    def add_stick(self, material, length, width, n, center, direction=(1, 0, 0), sleep_allowed=True):
        """휘는 막대(S01 축약 '휘는 막대는 재료군별 축약 모델'): 정사각 단면 width, n개 마디(같은 재료 부품의 결합체, M02)를
        회전 스프링 마디로 잇는다. 마디 강성 k = E·I / ℓ(Hencky 막대 사슬, I = w⁴/12), 휨 상한 M = 휨 강도 × w³/6을 넘으면 그 마디가 부러진다.
        결은 막대 방향. 마디끼리는 부딪치지 않는다(같은 묶음 번호). 반환: 막대 번호."""
        mat = materials.get(material); d = np.asarray(direction, float); d /= np.linalg.norm(d); c = np.asarray(center, float)
        a = np.cross([1.0, 0, 0], d); s_ = np.linalg.norm(a); cth = d[0]
        q = [1.0, 0, 0, 0] if s_ < 1e-9 else [np.cos(np.arctan2(s_, cth) / 2), *(a / s_ * np.sin(np.arctan2(s_, cth) / 2))]
        if s_ < 1e-9 and cth < 0: q = [0, 0, 0, 1.0]
        l = length / n; objs = [self.add_object(material, 'box', [l / 2, width / 2, width / 2], c + (-length / 2 + (i + 0.5) * l) * d, q=q, sleep_allowed=sleep_allowed, grain=[1, 0, 0]) for i in range(n)]
        sid = 3_000_000 + len(self.sticks); I = width ** 4 / 12; k = mat['youngs'] * I / l
        mseg = self.ledger[('object', objs[0])]; damp = 2 * self.STICK_ZETA * np.sqrt(k * mseg * l * l / 3)
        M = mat.get('bend_strength', 1e12) * width ** 3 / 6
        for o in objs: self.core.set_bind(self.objects[o]['body'], sid)
        joints = [self.core.elastic(self.objects[objs[i]]['body'], self.objects[objs[i + 1]]['body'], c + (-length / 2 + (i + 1) * l) * d, d, float(k), float(damp), 1e9, float(M), sid + 1 + i)
                  for i in range(n - 1)]
        self.sticks[sid] = dict(objs=objs, joints=joints, k=k, M=M, length=length, width=width)
        return sid

    def stick_parts(self, sid):
        """막대가 부러진 뒤의 토막들: 이어진 마디 물체 목록의 목록."""
        st = self.sticks[sid]; parts = [[st['objs'][0]]]
        for i, h in enumerate(st['joints']):
            if self.core.constraint_alive(h): parts[-1].append(st['objs'][i + 1])
            else: parts.append([st['objs'][i + 1]])
        return parts

    def grain_world(self, obj):
        """결 방향(세계). 결이 없는 물체는 None."""
        g = self.objects[obj].get('grain')
        if g is None: return None
        R, _ = self.body_frame(obj); return R @ g

    def body_frame(self, obj):
        from ..o_optics.scene import quat_mat
        b = self.objects[obj]['body']
        X = self.frozen[obj]['pose'] if b is None else self.core.poses64(np.array([b], np.uint32))[0]   # 얼린 물체는 기록 자세(A76)
        return quat_mat(np.asarray(X[None, 3:7], float))[0], np.asarray(X[:3], float)

    def centroids(self, objs):
        """물체들의 꼭짓점 평균(세계) — 자세를 한 번에 읽는다(물체마다 부르면 열·불 주기가 느려졌다)."""
        from ..o_optics.scene import quat_mat
        if not len(objs): return np.zeros((0, 3))
        X = self.core.poses64(np.array([self.objects[o]['body'] for o in objs], np.uint32))
        cl = np.array([self.geom.get(o)['V'].mean(0) if 'V' in self.geom.get(o) else np.zeros(3) for o in objs])
        return np.einsum('nij,nj->ni', quat_mat(X[:, 3:7]), cl) + X[:, :3]

    def mesh_world(self, obj):
        """정확한 메시를 세계 좌표로(꼭짓점, 모서리)."""
        from ..s_solids.section import edges
        g = self.geom.get(obj)
        if 'E' not in g: g['E'] = edges(g['F'] if 'F' in g else g['Fh'])     # 부품 형상(그릇)은 부품을 이은 메시
        R, x = self.body_frame(obj)
        return (g['V'] if 'V' in g else g['Vh']) @ R.T + x, g['E']

    def dust(self, material):
        k = ('dust', material)
        if k not in self.ledger.index: self.ledger.open(k)
        return k

    def remove_object(self, obj, to):
        """물체를 지우고 질량을 계정 to로 옮긴다(분진, 재 등)."""
        o = self.objects[obj]; b = o['body']
        self.ledger.transfer(('object', obj), to, self.ledger[('object', obj)])
        if b is None: self.frozen.pop(obj, None); return                  # 얼린 물체(보관 청크의 씨앗이 싹 틈)
        self.bonds.drop_obj(obj); self.nature.release(obj)
        self.core.remove_body(b); self.body_obj.pop(b, None); s = b & 0x7FFFFF
        self.slot_obj[s] = -1; self.slot_cut[s] = 0.0; self.slot_pig[s] = False; self.slot_adh[s] = False; self.slot_wear[s] = 0.0; self.slot_abr[s] = 1.0; o['body'] = None; self.changed.discard(b); self.removed.add(int(s))

    def throw(self, k, h, v_body):
        """던지기 놓기(A166, A 명령 하나): 개체 k의 손 h가 쥔 물체를 놓으며 그 속도를 v_body(몸통 기준, 몸통 따라 움직임 더함)로 바꾼다.
        속도는 물체 질량의 문헌 상한(body_spec.throw_vmax)까지. 바뀐 운동량의 반대는 그 어깨에서 몸통에, 늘어난 운동 에너지는 그 팔의 일(피로 W')로 센다.
        놓기 전 속도(운동량·일 셈)는 손 속도로 어림한다(쥔 물체는 손에 붙어 있다). shortcut: 몸통 위아래 속도는 넣지 않는다(고유감각에 없다). 반환: 준 속도(세계) 또는 None(쥔 것 없음)."""
        b = int(self.core.gripped(k, h)); o = self.body_obj.get(b)
        if b < 0 or o is None: return None
        from ..o_optics.scene import quat_mat
        m = float(self.core.mass_props(b)[0]); T = self.core.poses64(np.array([self.agents[k]['torso']], np.uint32))[0]; R = quat_mat(T[None, 3:7])[0]
        P = self.core.proprio()[k]; vt = np.array([P[0], P[1], 0.0]); v_old = R @ (P[35 + 3 * h:38 + 3 * h] + vt)   # 고유감각 열: 몸통 속도 0~2, 손 속도 35~40(몸통 기준)
        v = np.asarray(v_body, float); s, vmax = float(np.linalg.norm(v)), bs.throw_vmax(m)
        if s > vmax: v = v * (vmax / s)
        v_new = R @ (v + vt); dv = v_new - v_old
        self.core.release(k, h); self.core.set_velocity(b, v_new.astype(np.float32), np.zeros(3, np.float32))   # 돌림은 없앤다(shortcut: 손목 튕김 회전은 넣지 않는다)
        sh = T[:3] + R @ np.array([0.0, (1 if h == 0 else -1) * bs.SHOULDER['y'], bs.SHOULDER['z'] - bs.TORSO['z']])
        self.core.add_impulse(self.agents[k]['torso'], (-m * dv).astype(np.float32), sh)
        E = 0.5 * m * (v_new @ v_new - v_old @ v_old)
        if E > 0: (self.physio.wk0 if h == 0 else self.physio.wk1)[k] += E
        return v_new

    def wrap(self, k, h, pos_hand, turns, pull):
        """감기 결합(S05 축약, ARCHITECTURE 3.7절): 개체 k의 손 h가 쥔 끈(인장 강도가 있는 물체)을 손 기준 점 pos 둘레에 turns번 감아
        pull로 당긴다. 그 둘레 5 cm 안에서 서로 닿은 두 물체(끈·개체 몸 제외)를 고정 구속으로 묶는다. 물체 ID는 B에서 오지 않는다.
        상한(30 ms 창 평균): 힘 = min(2·감은 수·σ_t·끈 단면(가닥이 끊어진다), 2·감은 수·당긴 힘(당겨 둔 장력을 넘으면 감긴 끈이 미끄러진다)),
        토크 = 힘 × 지렛대(두 물체 가운데 작은 쪽 크기의 절반, ≤ 5 cm). 축약·미검증(끈 마찰의 캡스턴 증폭은 넣지 않았다).
        당김이 5 N 미만이면 헐거워 묶이지 않는다. 끈은 그 자리에 남아 첫 물체에 붙는다(보이는 것 = 부딪히는 것). 묶은 셋은 서로 부딪치지 않는다.
        반환: 묶음 번호 또는 None. shortcut: 끈의 모양(감긴 고리)은 그리지 않는다. 끈은 처음 모양 그대로 붙는다."""
        from ..s_solids.section import max_dim, min_thickness
        cord = int(self.core.gripped(k, h)); co = self.body_obj.get(cord)
        if cord < 0 or co is None: return None
        mat = materials.get(self.objects[co]['material'])
        if 'tensile_strength' not in mat or pull < 5.0 or turns < 1: return None
        X = self.core.poses64(np.array([self.agents[k]['hand'][h]], np.uint32))[0]
        from ..o_optics.scene import quat_mat
        P = quat_mat(X[None, 3:7])[0] @ np.asarray(pos_hand, float) + X[:3]
        rows = np.concatenate(self.events['pairs']) if self.events['pairs'] else np.zeros((0, 18))
        skip = self.agent_body_set() | {cord}; best = None
        for r in rows:
            a, b = int(r[0]), int(r[1])
            if a in skip or b in skip or a not in self.body_obj or b not in self.body_obj: continue
            d = np.linalg.norm(r[5:8] - P)
            if d < 0.05 and (best is None or d < best[0]): best = (d, a, b, r[5:8].copy())
        if best is None:                                           # 잠든 물체는 접촉 요약이 없다: 점에서 1 cm 안의 두 물체를 형상으로 찾는다
            near = []
            for o, v in self.objects.items():
                if v['body'] is None or v['body'] in skip or 'V' not in self.geom.get(o): continue
                Vw, _ = self.mesh_world(o); F = self.geom.get(o)['F']
                n = np.cross(Vw[F[:, 1]] - Vw[F[:, 0]], Vw[F[:, 2]] - Vw[F[:, 0]]); n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-300
                d = float(np.max(np.einsum('ij,ij->i', n, P - Vw[F[:, 0]])))   # 볼록체까지 부호 있는 거리(밖이면 +, 근사)
                if d <= 0.01: near.append((d, v['body']))
            if len(near) < 2: return None
            near.sort(); best = (0.0, near[0][1], near[1][1], P.copy())
        _, a, b, C = best; oa, ob = self.body_obj[a], self.body_obj[b]
        A = self.ledger[('object', co)] / mat['density'] / max_dim(self.geom.get(co)['V'])   # 끈 단면 = 부피 / 길이
        Fs, Fp = 2 * turns * mat['tensile_strength'] * A, 2 * turns * pull; F = min(Fs, Fp)   # 가닥이 끊어지거나, 당겨 둔 힘을 넘으면 감긴 끈이 미끄러진다
        lever = min(0.05, 0.5 * min(max_dim(self.geom.get(oa)['V']), max_dim(self.geom.get(ob)['V'])))
        g = 1000 + len(self.bindings)
        if self.objects[oa].get('static'): a, b, oa, ob = b, a, ob, oa                 # 끈은 움직이는 쪽에 붙인다
        self.core.release(k, h)
        h1 = self.core.bind(a, b, C, F, F * lever, g); h2 = self.core.bind(a, cord, C, F, F * lever, g)
        for x in (a, b, cord): self.core.set_bind(x, g)                  # 묶은 셋은 서로 부딪치지 않는다(쥐어도 유지, 코어 무리 필터)
        for kk in range(len(self.agents)):                               # 묶을 때 이미 쥔 쪽이 있으면 묶음 전부가 그 개체의 쥔 무리로
            for hh in (0, 1):
                if int(self.core.gripped(kk, hh)) in (a, b): self.core.group_bound(int(self.core.gripped(kk, hh)), kk, 1)
        self.bindings[g] = dict(bodies=(a, b), cord=cord, F=F, T=F * lever, cons=(h1, h2), turns=turns, pull=pull, mode='break' if Fs <= Fp else 'loosen', released=None)
        return g

    def _watch_bindings(self):
        """풀린 묶음(코어가 30 ms 창 상한으로 구속을 놓았다): 가닥 강도가 상한을 정했으면 끈이 끊어진다(가운데에서 두 토막),
        당긴 힘이 정했으면 감긴 끈이 미끄러져 풀린다(끈은 그대로). 묶였던 셋은 다시 서로 부딪친다."""
        for g, b in self.bindings.items():
            if b.get('released', 0) is not None or self.binding_alive(g): continue
            b['released'] = self.clock.tick; held = {int(self.core.gripped(k, h)) for k in range(len(self.agents)) for h in (0, 1)}
            for x in (*b['bodies'], b['cord']):
                if x in self.body_obj and self.objects[self.body_obj[x]]['body'] == x:
                    self.core.set_bind(x, 0)
                    if x not in held: self.core.set_group(x, -1)                   # 쥔 몸체만 쥔 개체 무리에 남는다
            co = self.body_obj.get(b['cord'])
            if b['mode'] == 'break' and co is not None and self.objects[co]['body'] is not None:
                V, _ = self.mesh_world(co); c = V.mean(0); _, _, Vt = np.linalg.svd(V - c); ax = Vt[0]
                b['pieces'] = self.split_object(co, ax, float(ax @ c))

    def binding_alive(self, g):
        return all(self.core.constraint_alive(c) for c in self.bindings[g]['cons'])

    def split_object(self, obj, m, c, gap=0.0):
        """세계 평면 m·x = c로 볼록 물체를 나눈다(S02·S04 → S03·M03). gap > 0이면 두 평면 사이 판은 분진(절단 홈).
        가장 큰 조각이 원래 물체로 남고(revision +1) 나머지는 부모의 속도·각속도를 이어받은 새 물체다. 가장 긴 치수가 D9 미만이거나 두께가 THIN 미만인 조각은 분진.
        반환: 남은 물체와 새 물체 id 목록(모두 분진이면 빈 목록)."""
        import manifold3d as m3
        from ..s_solids.section import max_dim, min_thickness
        o = self.objects[obj]; g = self.geom.get(obj); b = o['body']; rho = materials.get(o['material'])['density']
        X = self.core.poses64(np.array([b], np.uint32))[0]; R, x = self.body_frame(obj); v, wv = X[7:10], X[10:13]
        ml = R.T @ np.asarray(m, float); cl = float(c - np.asarray(m, float) @ x)
        body = m3.Manifold.hull_points(np.asarray(g['V'], float))
        pieces = [body.split_by_plane(ml.tolist(), cl + gap / 2)[0], body.split_by_plane(ml.tolist(), cl - gap / 2)[1]]
        meshes = []
        for pc in pieces:
            if pc.is_empty(): continue
            P = pc.to_mesh64().vert_properties[:, :3]
            if max_dim(P) < D9 or min_thickness(P) < THIN: continue
            hm = hull_mesh(P); meshes.append((hm.vertices, hm.faces, mesh_mass_props(hm.vertices, hm.faces, rho)))
        dust = self.dust(o['material'])
        if not meshes: self.remove_object(obj, dust); return []
        meshes.sort(key=lambda t: -t[2][0])
        _, com0, _ = mesh_mass_props(g['V'], g['F'], rho); c0 = R @ com0 + x
        V0, F0, (m0, com, I) = meshes[0]
        self.geom.edit(obj, V0, F0, self.core, self.ledger, b, dust); self.changed.add(b); o['kind'] = 'hull'
        self.core.set_velocity(b, (v + np.cross(wv, R @ com + x - c0)).astype(np.float32), wv.astype(np.float32))
        out = [obj]
        for V1, F1, (m1, com1, _) in meshes[1:]:
            short = float(m1) - self.ledger[dust]
            if 0 < short <= 1e-9 * max(float(m1), 1.0): self.ledger.absorb_rounding(dust, short)   # 조각 질량 합의 반올림(무거운 돌에서 1e-13 kg 꼴, A13 규칙)
            k = self.add_object(o['material'], 'hull', V1, X[:3], X[3:7], fund_from=dust, grain=o.get('grain'))   # 조각은 부모 몸체 좌표로 만든다: 결을 그대로 잇는다
            self.core.set_velocity(self.objects[k]['body'], (v + np.cross(wv, R @ com1 + x - c0)).astype(np.float32), wv.astype(np.float32))
            for f in self.split_hooks: f(obj, k)
            out.append(k)
        return out

    def add_agent(self, x, y, yaw, seat=None, parents=(), fund=None):
        """seat: C 칸(없으면 산 사람이 쓰지 않는 가장 작은 칸). fund: 몸 물을 가져올 계정(없으면 세계를 만들 때처럼 새로 연다, 보충은 바깥 계정)."""
        if seat is None: used = {self.people[p]['seat'] for p in self.person_of}; seat = next(s for s in range(len(self.people) + 1) if s not in used)
        k, ids = ka.add_agent(self.core, x, y, yaw, self.ground(x, y))
        self.people.append(dict(seat=int(seat), home=(float(x), float(y), float(yaw)), born=int(self.clock.tick), died=None, parents=tuple(parents), corpse=None)); self.person_of.append(len(self.people) - 1)
        self._agent_set_n = -1; self.__dict__.pop('_torso_ids', None); self.acoustics._tid = None
        self.agents.append(ids); self.gaze = np.append(getattr(self, 'gaze', np.zeros(0)), 0.0); self.gaze_yaw = np.append(self.gaze_yaw, 0.0); self.posture = np.append(self.posture, 0).astype(int); self.torso_shape.append(None); self.changed.update([ids['torso'], *ids['upper'], *ids['fore'], *ids['hand']])
        for o, f in ((self, 'last_touch'), (self, 'last_sat'), (self, 'last_touch_fine'), (self, 'last_tension'), (self.acoustics, 'out')):   # 직전 제어 틱의 개체별 배열: 새 사람은 0(remove_agent와 짝, A158)
            v = getattr(o, f, None)
            if v is not None and len(v) == k: setattr(o, f, np.concatenate([v, np.zeros((1, *v.shape[1:]), v.dtype)]))
        self.bodywater.add(k); self.physio.add(k, x, y, fund); return k

    def ground(self, x, y):
        """세계 좌표 (x, y)의 상세 지형 높이(쌍선형 근사, terrain.height_at). 곁 창(A84)이면 그 높이장. 언 못 판(A91)이 있으면 그 윗면(밟는 곳)."""
        if not self.in_window((x, y)):
            for sd in self.side.values():
                if self.in_window((x, y), sd['origin']): return terrain.height_at(sd['H'], x - sd['origin'][0], y - sd['origin'][1])
        z = terrain.height_at(self.H, x - self.origin[0], y - self.origin[1])
        o = self.ice.over
        return z + terrain.height_at(o, x - self.origin[0], y - self.origin[1]) if o is not None and o.shape == self.H.shape and self.ice.body == self.terrain_body else z

    # ---- 곁 창(A84): 개체가 흩어지면 그 청크마다 지형 높이장과 몸체를 둔다. 필드(물 흐름·공기)는 첫 창에만, 흙·물 격자는 한 시간마다 ----
    def in_any_window(self, p):
        return self.in_window(p) or any(self.in_window(p, sd['origin']) for sd in self.side.values())

    def edit_terrain(self, tb, j0, i0, blk):
        """지형 표본 고치기(파기, A89): 코어 높이장(SetHeights)과 몸체 표, Python 높이 H·삼각형, 그 창의 물 바닥(지표수 칸 바닥)을 같이 바꾼다.
        H·삼각형은 Jolt 삼각형에서 다시 읽는다(충돌·시각·수문이 같은 값, A2)."""
        self.core.set_terrain(int(tb), int(j0), int(i0), np.asarray(blk, np.float32))
        xs = np.linspace(-terrain.HALF, terrain.HALF, terrain.N)
        if tb == self.terrain_body:
            self.terrain_tris, H = terrain_truth(self.core, tb, xs, self.origin); self.H = H = self.ice.ground_H(H); wat = self.water
        else:
            c, sd = next((c, sd) for c, sd in self.side.items() if sd['body'] == tb)
            sd['tris'], sd['H'] = terrain_truth(self.core, tb, xs, sd['origin']); wat = self.dormant[sd['home']]['water']; H = sd['H']; self.dormant[sd['home']]['H'] = H
        wat.surf.z = np.asarray(H, float)[1::2, 1::2].copy()
        self.terrain_changed = True                                          # 렌더·관찰자는 지형만 다시 받는다(A99: 전체 장면을 보내면 관찰자가 약 2초 멈췄다)

    def all_terrain_tris(self):
        return np.concatenate([self.terrain_tris] + [sd['tris'] for c, sd in sorted(self.side.items())]) if self.side else self.terrain_tris

    def _terrain_body(self, org):
        xs, H0 = terrain.generate(self.seed, center=org, streams=self.streams, relief=self.relief); soil_m = materials.get('soil')
        b = self.core.add_body(ka.HF, np.concatenate([[terrain.N, xs[1] - xs[0]], H0.ravel()]).astype(np.float32), np.array([*org, 0.0]), np.array([1, 0, 0, 0], np.float32),
                               ka.STATIC, ka.L_STATIC, soil_m['friction'], 0.0, soil_m['rolling'], 0.0, np.zeros(9, np.float32), False, False, -1, False)
        T, H = terrain_truth(self.core, b, xs, org); return b, T, H

    def _thaw_inside(self, org):
        for o in sorted(self.frozen):
            r = self.frozen[o]
            if not self.in_window(r['pose'], org): continue
            sp = self.frozen.pop(o)['spec']
            b = self.core.add_body(sp['kind'], np.asarray(sp['p'], np.float32), r['pose'][:3], r['pose'][3:7].astype(np.float32), sp['motion'], sp['layer'], sp['friction'], sp['restitution'], sp['rolling'],
                                   sp['mass'], np.asarray(sp['inertia'], np.float32), sp['allow_sleep'], sp['linear_cast'], o, False)
            self.core.set_rev(b, sp['rev']); self.objects[o]['body'] = b; self.body_obj[b] = o; self._index(o); self.changed.add(b)
            if o in self.animals.a and self.animals.a[o]['alive']: self.core.set_upright(b, True)   # 산 동물은 서 있는 몸(기울기 잠금)

    def animal_bodies(self):
        """산 동물의 몸체(늘 깨어 있다)."""
        return {self.objects[o]['body'] for o, st in self.animals.a.items() if st['alive'] and self.objects[o]['body'] is not None}

    def side_waters(self):
        """곁 창들의 물 모듈(보관 청크 꼴, A84·A94)."""
        return [self.dormant[sd['home']]['water'] for c, sd in sorted(self.side.items()) if sd['home'] in self.dormant]

    def _add_side(self, chunk):
        from .chunks import HALF as CH
        from ..f_fluids.water import Water
        org = np.array([128.0 * chunk[0], 128.0 * chunk[1]]); home = (chunk[1] + CH, chunk[0] + CH)
        b, T, H = self._terrain_body(org)
        B0, Hb0 = float(self.chunks.B[home]), float(self.chunks.Hb[home])
        if home not in self.dormant:                                            # 집계 값으로 1 m 격자를 채운다(보관 이름의 계정으로)
            wat = Water(self, H=H, origin=org); L = self.ledger
            for obj, attr, acc in zip((wat.surf, wat.soil, wat.soil), ('ACCOUNT', 'ACCOUNT', 'N_ACCOUNT'), self._dormant_names(home)):
                if acc not in L.index: L.open(acc)
                setattr(obj, attr, acc)
            wat.soil.S[:] = 0.0; wat.soil.N[:] = 0.0; wat.soil.dormant = True
            self.chunks.to_detail(self, ij=home, wat=wat); self.dormant[home] = dict(water=wat, H=H, origin=org)
        self.side[tuple(chunk)] = dict(body=b, H=H, tris=T, origin=org, home=home)
        self._thaw_inside(org); self.plants.thawed(); self.nature.reattach(); self.nature.populate(chunk, B0, Hb0); self.scene_reset = True

    def _drop_side(self, chunk):
        """곁 창을 거둔다: 개체가 없고 안의 물체가 모두 잠들었을 때만(산 동물은 늘 깨어 있어 함께 얼린다, move_detail과 같다, A163).
        물체는 얼리고, 흙·물 격자는 보관(식물·용기·샘) 또는 집계로."""
        sd = self.side[chunk]; org = sd['origin']; hf = terrain.HALF
        if self.agents and (np.abs(self.core.poses64(np.array([a['torso'] for a in self.agents], np.uint32))[:, :2] - org).max(1) < hf).any(): return False
        objs = [o for o, r in self.objects.items() if r['body'] is not None]   # 위치는 한 번에 읽는다(A163: 제어 틱마다 물체 하나씩 읽었다)
        X = self.core.poses64(np.array([self.objects[o]['body'] for o in objs], np.uint32)) if objs else np.zeros((0, 7))
        inside = [objs[i] for i in np.flatnonzero(np.abs(X[:, :2] - org).max(1) < hf)]
        beasts = self.animal_bodies()
        if any(self.objects[o]['body'] not in beasts and self.core.is_active(self.objects[o]['body']) for o in inside): return False
        for o in sorted(inside): self.freeze_object(o)
        self.core.remove_body(sd['body']); del self.side[chunk]
        d = self.dormant[sd['home']]; wat = d['water']
        keep = wat.springs or wat.containers.c or any(self.in_window((r['x'], r['y']), org) for r in self.plants.p.values())
        if not keep:
            self.chunks.to_aggregate(self, ij=sd['home'], wat=wat); del self.dormant[sd['home']]
        self.scene_reset = True; return True

    def _settle_woken(self, max_s=30.0):
        """빨리감기 중 한 시간 과정(씨앗이 싹 터 몸체가 사라짐, 줄기 형상 바뀜)이 이웃 몸체를 깨우면(J-6) 같은 시계로 상세 물리를 돌려 잠재운다.
        받침이 사라졌으면 떨어지는 것도 물리다(그 자리에 얼리지 않는다). max_s 안에 잠들지 않으면 멈춘다."""
        for _ in range(int(round(max_s / (PERIODS['control'] * DT)))):
            self.control_tick()
            if not [x for x in self.core.active_ids() if x in self.body_obj]: return
        raise RuntimeError('fast_forward: woken bodies did not settle')

    def move_detail(self, chunk, freeze_awake=False):
        """상세 창을 다른 청크로 옮긴다(청크 스트리밍, A76). 개체가 없고 물체가 모두 잠들었을 때만(빨리감기와 같은 조건).
        앞 청크: 흙·질소·고인 물을 집계로(A74), 공기 격자의 기체는 바깥 계정으로, 새 창 밖의 물체는 몸체를 지우고 기록으로 얼린다.
        새 청크: 지형 높이장·흙·물·공기 격자를 그 청크에 만들고(A75) 집계 값으로 채운다. 얼려 둔 물체 가운데 새 창 안의 것을 되살린다.
        shortcut: 개체가 걸어서 청크 경계를 넘는 동안의 옮기기(몸통 높이의 지형 추종, 창 여럿)는 아직 없다. 렌더 프로세스는 전체 장면을 다시 받아야 한다.
        freeze_awake: 창 밖에서 깨어 있는 물체도 그 자세로 얼린다(속도를 잃는다: 개체 없는 세계에서 시점을 따라갈 때, A97·A98)."""
        new_o = np.array([128.0 * chunk[0], 128.0 * chunk[1]]); hf = terrain.HALF
        sides = [sd['origin'] for c, sd in self.side.items() if tuple(c) != tuple(chunk)]
        def covered(p): return np.abs(np.asarray(p[:2]) - new_o).max() < hf or any(self.in_window(p, o) for o in sides)
        for a in self.agents:                                                # 개체는 모두 새 창이나 곁 창 안이어야 한다(A79·A84)
            x = self.core.poses64(np.array([a['torso']], np.uint32))[0]
            if not covered(x): raise RuntimeError('move_detail: an agent is outside the new window')
        held = {int(self.core.gripped(k, h)) for k in range(len(self.agents)) for h in (0, 1)}; beasts = self.animal_bodies()
        for b in self.core.active_ids():
            if (b in self.body_obj or b in held) and b not in beasts and not (freeze_awake and b not in held):   # 산 동물은 늘 깨어 있다: 창 밖이면 얼린다(아래)
                x = self.core.poses64(np.array([b], np.uint32))[0]
                if not covered(x): raise RuntimeError('move_detail: an awake body is outside the new window')
        if self.clock.tick % PERIODS['control']: raise RuntimeError('move_detail only at control tick boundary')
        from .chunks import HALF as CH
        from ..f_fluids.air import Air
        from ..f_fluids.water import Water
        L = self.ledger; ext = ('external', 'world'); old_home = self.chunks.home
        if tuple(chunk) in self.side:                                           # 곁 창을 첫 창으로: 그 높이장은 새로 만든다(보관 격자는 그대로 쓴다)
            sd = self.side.pop(tuple(chunk)); self.core.remove_body(sd['body'])
        if self._needs_keep():                                                  # 식물·용기·샘이 있는 청크는 1 m 격자째 보관(A83)
            self.dormant[old_home] = dict(water=self.water, H=self.H, origin=self.origin.copy()); self._rename_water(self.water, old_home)
        else:
            self.chunks.to_aggregate(self)
        for sp in self.air.f:
            if self.air.account(sp) in L.index and L[self.air.account(sp)] > 0: L.transfer(self.air.account(sp), ext, L[self.air.account(sp)])
        self.detail_chunk = tuple(int(c) for c in chunk); self.origin = np.array([128.0 * self.detail_chunk[0], 128.0 * self.detail_chunk[1]])
        half = terrain.HALF
        def inside(p): return abs(p[0] - self.origin[0]) < half and abs(p[1] - self.origin[1]) < half
        awake = set(self.core.active_ids())                                 # 얼리기 전에 본다: 나무 이음을 풀면 수관·가지가 깨어난다(A101)
        for o in sorted(self.objects):                                       # 새 창 밖의 몸체는 기록으로
            r = self.objects[o]
            if r['body'] is None: continue
            X = self.core.poses64(np.array([r['body']], np.uint32))[0]
            if inside(X) or (r['body'] in awake and r['body'] not in beasts and not freeze_awake) or any(self.in_window(X, o_) for o_ in sides): continue
            self.freeze_object(o)
        self.core.remove_body(self.terrain_body)
        xs, H0 = terrain.generate(self.seed, center=self.origin, streams=self.streams, relief=self.relief); soil_m = materials.get('soil')
        self.terrain_body = self.core.add_body(ka.HF, np.concatenate([[terrain.N, xs[1] - xs[0]], H0.ravel()]).astype(np.float32), np.array([*self.origin, 0.0]), np.array([1, 0, 0, 0], np.float32),
                                               ka.STATIC, ka.L_STATIC, soil_m['friction'], 0.0, soil_m['rolling'], 0.0, np.zeros(9, np.float32), False, False, -1, False)
        self.terrain_tris, self.H = terrain_truth(self.core, self.terrain_body, xs, self.origin)
        self.air_args['center'] = (float(self.origin[0]), float(self.origin[1]))
        self.air = Air(_Dummy(), **self.air_args); self.air.w = self
        for sp in self.air.f:
            kg = float(self.air.f[sp].sum())
            if kg > 0: L.transfer(ext, self.air.account(sp), kg)
        new_home = (self.detail_chunk[1] + CH, self.detail_chunk[0] + CH); B0, Hb0 = float(self.chunks.B[new_home]), float(self.chunks.Hb[new_home])   # 자연 채우기(A96)는 집계 생체량을 읽는다(상세로 바꾸면 0)
        if new_home in self.dormant:                                            # 보관한 청크로 돌아왔다: 그 격자를 그대로 되살린다
            d = self.dormant.pop(new_home); self.water = d['water']; self._rename_water(self.water, None); self.chunks.home = new_home
        else:
            self.water = Water(self); soil = self.water.soil; soil.S[:] = 0.0; soil.N[:] = 0.0     # 계정은 앞 청크에서 0이 됐다. 집계 값으로 채운다
            if old_home not in self.dormant: self.chunks.detail[old_home] = False
            self.chunks.home = new_home; self.chunks.to_detail(self)
        self._set_weather(self.clock.tick // self.HOUR * self.HOUR)
        self._thaw_inside(self.origin)                                       # 새 창 안의 얼린 물체를 되살린다
        self.plants.thawed(); self.nature.reattach(); self.nature.populate(self.detail_chunk, B0, Hb0)
        self.ledger.check_closed(); self.water.check(); self.air.check(); self.chunks.check(); self._check_dormant()
        self.__dict__.pop('_torso_ids', None); self.scene_reset = True              # 렌더·관찰자는 전체 장면을 다시 받는다

    # ---- 보관 청크(A83): 식물·용기·샘이 있는 청크를 떠날 때 1 m 흙·물 격자를 그대로 둔다 ----
    def in_window(self, p, origin=None):
        o = self.origin if origin is None else origin; return abs(p[0] - o[0]) < terrain.HALF and abs(p[1] - o[1]) < terrain.HALF

    def _needs_keep(self):
        if self.water.springs or self.water.containers.c: return True
        return any(self.in_window((r['x'], r['y'])) for r in self.plants.p.values())

    @staticmethod
    def _dormant_names(ij): return (('water', 'surface', 'kept') + tuple(ij), ('water', 'soil', 'kept') + tuple(ij), ('nutrient', 'soil', 'kept') + tuple(ij))

    def _rename_water(self, wat, ij):
        """물 모듈의 지표수·흙 물·흙 질소 계정 이름을 보관용(ij) 또는 상세용(None)으로 바꾼다(잔액은 이체)."""
        L = self.ledger; new = self._dormant_names(ij) if ij is not None else (('water', 'surface'), ('water', 'soil'), ('nutrient', 'soil'))
        for obj, attr, acc in ((wat.surf, 'ACCOUNT', new[0]), (wat.soil, 'ACCOUNT', new[1]), (wat.soil, 'N_ACCOUNT', new[2])):
            old = getattr(obj, attr)
            if old == acc: continue
            if acc not in L.index: L.open(acc)
            if L[old] > 0: L.transfer(old, acc, L[old])
            setattr(obj, attr, acc)
        wat.soil.dormant = ij is not None

    def soil_at(self, x, y):
        """(x, y)를 덮는 흙 격자(상세 창 또는 보관 청크의 물 모듈). 없으면 None(집계 청크)."""
        if self.in_window((x, y)): return self.water
        for d in self.dormant.values():
            if self.in_window((x, y), d['origin']): return d['water']
        return None

    def _dormant_hour(self, wx):
        """보관 청크의 흙 버킷을 한 시간 dt로(빨리감기와 같은 식). 고인 물은 흐르지 않는다(shortcut, 빨리감기와 같다)."""
        for d in self.dormant.values():
            so = d['water'].soil; so.weather(wx); so.step(self.HOUR * DT)

    def _check_dormant(self):
        for d in self.dormant.values(): d['water'].check()

    def freeze_object(self, o):
        """몸체를 지우고 기록(자세, 몸체 표 행)으로 얼린다(A76). 질량 장부·형상·물성 상태는 그대로다."""
        r = self.objects[o]; b = r['body']; X = self.core.poses64(np.array([b], np.uint32))[0]
        self.frozen[o] = dict(pose=X[:7].copy(), spec=self.core.spec(b)); self.bonds.drop_obj(o); self.nature.release(o)
        self.core.remove_body(b); self.body_obj.pop(b, None); self.slot_obj[b & 0x7FFFFF] = -1; r['body'] = None; self.removed.add(int(b & 0x7FFFFF))

    def follow_agents(self):
        """창이 개체를 따라간다(A79·A84). 개체마다 지금 든 창(첫 창, 곁 창)을 쓰고, 어느 창 밖으로 나가면 바로 그 청크가 필요하다.
        첫 창에 개체가 없으면 개체가 가장 많은 청크로 첫 창을 옮기고, 나머지 청크는 곁 창으로 연다. 개체가 없는 곁 창은 거둔다. 바뀌었으면 True.
        shortcut: 곁 창에는 물 흐름·용기·공기 격자가 없다(흙·물 격자는 한 시간마다, 공기 온도·냄새는 첫 창 격자 값)."""
        if not self.agents: return False
        C = self.core.poses64(np.array([a['torso'] for a in self.agents], np.uint32))[:, :2]; need = []
        for c in C:
            if self.in_window(c): need.append(self.detail_chunk); continue
            sc = [k for k, sd in self.side.items() if self.in_window(c, sd['origin'])]
            if sc: need.append(sc[0]); continue
            need.append(tuple(int(v) for v in np.floor((c + 64.0) / 128.0)))        # 어느 창 밖이면 바로 그 청크(땅이 없다. 곁 창이 있으면 창이 오락가락하지 않는다)
        occ = sorted(set(need)); changed = False
        target = self.detail_chunk if self.detail_chunk in occ else max(occ, key=lambda k: (need.count(k), -occ.index(k)))
        for c in occ:                                                            # 곁 창부터(첫 창을 옮길 때 모든 개체가 어느 창에 들어 있게). 옮길 청크도: 옮기지 못하면 곁 창이 땅이다
            if c != self.detail_chunk and c not in self.side: self._add_side(c); changed = True
        if target != self.detail_chunk:
            try: self.move_detail(target); changed = True
            except RuntimeError: pass                                            # 옛 창에 깨어 있는 물체: 첫 창은 그대로, 빈 곁 창은 아래에서 거둔다(A170)
        for c in sorted(self.side):
            if c not in occ and self._drop_side(c): changed = True
        return changed

    def turn_head(self, pitch, yaw, k=slice(None)):
        """고개 숙임·좌우를 명령 각도 쪽으로 한 제어 틱만큼 돌린다(목 각속도 상한 NECK_W, A159). 관측 gaze·gaze_yaw는 이 실제 각도다."""
        from ..i_interface.contract import NECK_W
        s = NECK_W * PERIODS['control'] * DT
        self.gaze[k] = self.gaze[k] + np.clip(pitch - self.gaze[k], -s, s); self.gaze_yaw[k] = self.gaze_yaw[k] + np.clip(yaw - self.gaze_yaw[k], -s, s)

    def remove_agent(self, k=None):
        """개체 k(기본 마지막)가 세계를 떠난다(B 연결이 끝남. P06 빨리감기는 개체가 없을 때만). 몸체를 지우고 쥔 것은 놓는다.
        뒤 개체의 번호가 하나씩 당겨진다(코어·몸 계정·생리·몸과 물 배열이 함께)."""
        k = len(self.agents) - 1 if k is None else int(k)
        a = self.agents.pop(k); self.core.remove_agent(k); p = self.person_of.pop(k)
        if self.people[p]['died'] is None: self.people[p]['died'] = int(self.clock.tick)
        for b in [a['torso'], *a['upper'], *a['fore'], *a['hand']]: self.changed.discard(b); self.removed.add(int(b & 0x7FFFFF))
        self.gaze = np.delete(self.gaze, k); self.gaze_yaw = np.delete(self.gaze_yaw, k); self.posture = np.delete(self.posture, k); self.torso_shape.pop(k); self.physio.remove(k); self.bodywater.remove(k)
        for f in ('last_touch', 'last_sat', 'last_touch_fine', 'last_tension'):                                    # 직전 제어 틱의 개체별 배열
            v = getattr(self, f, None)
            if v is not None and len(v) > k: setattr(self, f, np.delete(v, k, axis=0))
        self._agent_set_n = -1; self.__dict__.pop('_torso_ids', None); self.acoustics._tid = None
        self.acoustics.jobs = []; self.acoustics.renderer = None; self.acoustics.out = None   # 소리 작업은 개체 수에 묶여 있다. shortcut: 남은 개체가 듣던 1초 안의 소리도 끊긴다
        self.squatting = any(s is not None for s in self.torso_shape)

    def _arrive(self):
        """때가 된 도착: 앞 사람의 처음 자리, 막혔으면 그 둘레 1.5 m·3 m 고리 8방향(처음 방향부터)에서 첫 빈자리로 어른 한 명이 들어온다.
        빈자리 = 상세 창 안, 산 사람 몸통에서 ARRIVE_CLEAR 넘게, 물체 겉(몸체 원점에서 꼭짓점까지 가장 먼 거리)에서 ARRIVE_CLEAR 넘게. 없으면 1초 뒤 다시.
        몸 물·위 계정은 바깥 계정에서 온다(이주: 살아 있는 몸의 마른 몫은 지금처럼 장부 밖)."""
        from ..o_optics.scene import quat_mat
        due = [a for a in self.arrivals if a[0] <= self.clock.tick]
        if not due: return
        T = self.core.poses64(np.array([a['torso'] for a in self.agents], np.uint32))[:, :2] if self.agents else np.zeros((0, 2))
        objs = [o for o, d in self.objects.items() if d.get('body') is not None]
        X = self.core.poses64(np.array([self.objects[o]['body'] for o in objs], np.uint32)) if objs else np.zeros((0, 7))
        for a in due:
            x0, y0, yaw = self.people[a[1]]['home']
            spots = [(x0, y0)] + [(x0 + r * np.cos(yaw + i * np.pi / 4), y0 + r * np.sin(yaw + i * np.pi / 4)) for r in (1.5, 3.0) for i in range(8)]
            for p in spots:
                p = np.array(p)
                if not self.in_any_window(p) or (len(T) and np.min(np.linalg.norm(T - p, axis=1)) <= ARRIVE_CLEAR): continue
                near = np.nonzero(np.linalg.norm(X[:, :2] - p, axis=1) < 15.0)[0]
                if any(np.linalg.norm(X[i, :2] - p) - self._reach(objs[i]) <= ARRIVE_CLEAR for i in near): continue
                self.arrivals.remove(a)
                self.add_agent(p[0], p[1], yaw, seat=self.people[a[1]]['seat'], fund=('external', 'world'))
                T = np.vstack([T, p]); break

    def _reach(self, o):
        """물체 몸체 원점에서 겉까지 가장 먼 거리 m(점 구름·상자는 꼭짓점, 공·캡슐은 기본 형상)."""
        g = self.geom.get(o)
        V = g.get('V', g.get('Vh'))                                       # 용기(compound)는 부품을 이은 메시
        if V is not None: return float(np.max(np.linalg.norm(V, axis=1)))
        pr = g['primitive']; return float(pr[1] + pr[2]) if pr[0] == 'capsule' else float(pr[1])

    def lying(self, k):
        """개체 k가 다 누웠나(몸통 캡슐이 누운 꼴)."""
        s = self.torso_shape[k]; return s is not None and len(s) == 4

    def body_posture(self):
        """실제로 따르는 자세: 명령 자세, 단 의식을 잃었거나 자는 개체는 눕는다(쓰러진다, B 생리)."""
        p = self.posture.copy(); ph = self.physio
        if len(ph.T) == len(p): p[ph.out | ph.asleep] = 2
        return p

    def _apply_posture(self):
        """자세 명령(M9): 코어가 몸통을 스텝마다 낮추거나 올리고, 여기서는 이 제어 틱이 끝날 때의 깊이로 몸통 캡슐을 맞춘다
        (내려갈 때는 먼저 줄이고 올라갈 때는 늦게 늘려 맨 아래가 땅에 닿지 않는다). 쪼그린 동안 걷는 속도 상한은 0.3 m/s."""
        q = bs.SQUAT; dmax = q['rate'] * PERIODS['control'] * DT; bw = self.bodywater; pcap = self.physio.cap(); post = self.body_posture()
        for k, a in enumerate(self.agents):
            goal = (0.0, q['depth'], bs.LIE['depth'])[post[k]]; d = self.core.squat_depth(k)
            if len(bw.lift) > k and bw.lift[k] > 0: goal = -float(bw.lift[k])   # 깊은 물: 몸통을 들어 뜬다(A102, 쪼그림보다 먼저)
            wcap = float(min(bs.RUN, bw.cap[k])) if len(bw.lift) > k else bs.RUN   # 물속 걷기 상한
            wcap = min(wcap, float(pcap[k]))                                    # 생리 상한(물을 잃음)
            if goal == d and self.torso_shape[k] is None and not post[k]:
                self.core.set_vmax(k, wcap); continue                        # 다 일어섰다: 쪼그림 상한을 푼다(처음 꼴은 여기서 빠져 0.3 m/s가 남았다)
            self.core.set_squat(k, goal); self.core.set_vmax(k, 0.0 if post[k] == 2 else min(wcap, q['walk'] if goal > 0 or d > 0 else bs.RUN))
            dn = d + float(np.clip(goal - d, -dmax, dmax))
            p = list(bs.LIE['shape']) if post[k] == 2 and dn >= bs.LIE['depth'] - 1e-6 else bs.torso_capsule(dn)   # 다 낮췄으면 캡슐을 눕힌다
            if p != (self.torso_shape[k] or bs.torso_capsule(0.0)):
                self.core.reshape(a['torso'], ka.CAPSULE, np.asarray(p, np.float32)); self.changed.add(a['torso'])
                self.torso_shape[k] = None if len(p) == 2 else p
        self.squatting = any(s is not None for s in self.torso_shape) or any(self.core.squat_depth(k) for k in range(len(self.agents)))

    def _corpses(self):
        """죽어 다 누운 개체를 살 물체(같은 길이의 누운 캡슐, 몸 질량 60 kg)로 바꾸고 개체를 뺀다. 질량은 몸 물·위 계정에서, 모자란 몫(몸의 마른 몫,
        장부 밖에 있던 것)은 바깥 계정에서 온다. shortcut: 사체는 캡슐 하나다(팔이 없다). 무게 중심·속도는 몸통 것을 쓴다."""
        from ..b_body import physiology as P
        from ..m_matter import materials
        from ..o_optics.scene import quat_mat
        for k in sorted(np.nonzero(self.physio.dead)[0], reverse=True):
            if not self.lying(k): continue
            X = self.core.poses64(np.array([self.agents[k]['torso']], np.uint32))[0]
            rho = materials.get('flesh')['density']; h = bs.LIE['shape'][0]
            r = max(float(x.real) for x in np.roots([4 / 3 * np.pi, 2 * np.pi * h, 0.0, -P.MASS / rho]) if abs(x.imag) < 1e-9 and x.real > 0)   # ρ(π r² 2h + 4/3 π r³) = 60 kg
            m = rho * (np.pi * r * r * 2 * h + 4 / 3 * np.pi * r ** 3)
            L = self.ledger; fund = ('body', 'corpse')
            if fund not in L.index: L.open(fund, 0.0)
            for acc in (P.water_acc(k), P.food_acc(k)):
                L.transfer(acc, fund, min(L[acc], m - L[fund]))
            if L[fund] < m: L.transfer(('external', 'world'), fund, m - L[fund])
            qx = np.array([np.cos(np.pi / 4), 0.0, np.sin(np.pi / 4), 0.0])                   # 몸체 z(캡슐 축) → 몸통 x(누운 축): y축 둘레 +90°
            w0, x0, y0, z0 = X[3:7]; w1, x1, y1, z1 = qx
            q = [w0 * w1 - x0 * x1 - y0 * y1 - z0 * z1, w0 * x1 + x0 * w1 + y0 * z1 - z0 * y1, w0 * y1 - x0 * z1 + y0 * w1 + z0 * x1, w0 * z1 + x0 * y1 - y0 * x1 + z0 * w1]
            for acc in (P.water_acc(k), P.food_acc(k)): L.rename(acc, acc[:2] + ('dead', int(self.clock.tick), int(k)))   # 빈 계정은 이름만 남긴다
            dead_p = self.person_of[k]; self.remove_agent(k)
            for j in range(k + 1, len(self.agents) + 1):
                for acc in (P.water_acc, P.food_acc): L.rename(acc(j), acc(j - 1))
            o = self.add_object('flesh', 'capsule', [h, r], X[:3], q, fund_from=fund)
            self.corpses = getattr(self, 'corpses', []) + [(int(self.clock.tick), int(k), o)]   # (틱, 개체 번호, 사체 물체) 기록
            self.people[dead_p]['corpse'] = o
            if self.birth == 1: self.arrivals.append((int(self.clock.tick) + int(round(self.birth_delay_s / DT)), dead_p))   # 보충(A135): 그 사람 자리에 새 사람

    def poke(self, body, J, point, tick=None):
        """힘 기반 조작(I03): 다음 제어 틱 시작에 충격량을 건다. 상한은 호출한 쪽(관찰자)이 건다."""
        self.pending.append((self.clock.tick if tick is None else tick, int(body), np.asarray(J, np.float32), np.asarray(point, float)))

    # ---- 진행 ----
    def control_tick(self, commands=None):
        """한 제어 틱(5 스텝). 시각 경계(16틱)에서 나눠 돌려 프레임 시각이 정확하다."""
        if commands is not None: self.core.set_commands(np.asarray(commands, np.float32))
        wading = self.bodywater.step(PERIODS['control'] * DT) if self.agents else False
        ph = self.physio
        if self.squatting or self.posture.any() or wading or ph.out.any() or ph.asleep.any(): self._apply_posture()
        due = [p for p in self.pending if p[0] <= self.clock.tick]; self.pending = [p for p in self.pending if p[0] > self.clock.tick]
        for _, b, J, P in due:
            self.core.add_impulse(b, J, P); self.inputs.append((self.clock.tick, b, J, P))
        n = PERIODS['control']; k0 = self.clock.tick
        cuts = sorted(set(self.clock.boundaries(n, PERIODS['frame']) + [k0 + n]))
        touch = None; tens = None; steps = 0; self.fwork = {}
        for e in self.events.values(): e.clear()
        for cut in cuts:
            m = cut - self.clock.tick
            r = self.core.advance(m); self.clock.advance(m)
            for key in self.events:
                if len(r[key]): self.events[key].append(r[key])
            for bid, w in r['fwork']: self.fwork[int(bid)] = self.fwork.get(int(bid), 0.0) + w
            touch = r['touch'] * m if touch is None else touch + r['touch'] * m; tens = r['tension'] * m if tens is None else tens + r['tension'] * m; steps += m
            self.last_sat = r['sat'] if self.last_sat is None or steps == m else np.maximum(self.last_sat, r['sat'])
            if cut % PERIODS['frame'] == 0:
                for f in self.on_frame: f(cut)
            for period, fn in self.periodic_core + self.periodic:
                if cut % period == 0: fn(cut)
        fine = touch / max(steps, 1); fine[..., 3] = np.sqrt(fine[..., 3])    # 진동: 2차 차분 법선 힘의 실효값(N)
        self.last_touch_fine = fine; self.last_tension = tens / max(steps, 1)
        self.last_touch = np.add.reduceat(fine[..., :3], bs.FINE_STARTS, axis=1) if len(fine) else np.zeros((0, bs.TOUCH_CELLS, 3), np.float32)
        self.physio.turn(steps * DT)                                         # 어지러움: 이 제어 틱의 머리 회전(A160)
        # 사건 소비(2절 4): 깨짐·절단 → 형상 변경 → 조각 등록
        import time
        t0 = time.perf_counter(); imp = self.events['impact']; prs = self.events['pairs']
        if imp:
            I = np.concatenate(imp); self.fracture.consume(I)
            if self.animals.a: self.animals.consume(I)
            if self.agents: self.physio.consume(I)                          # 개체 몸 부상(B BP5)
        if prs:
            P = np.concatenate(prs); self.cutting.consume(P, DT); self.marks.consume(P, DT)
            Pw = P
            if self.animals.a:                                                 # 산 동물의 미끄러지는 몸은 다리를 대신한다(A99): 땅을 파거나 마찰열·마모를 내지 않는다
                beasts = np.fromiter(self.animal_bodies(), np.int64)
                if len(beasts): Pw = P[~(np.isin(P[:, 0].astype(np.int64), beasts) | np.isin(P[:, 1].astype(np.int64), beasts))]
            if self._has_wear(): self.wear.consume(Pw, DT)
            self.dig.consume(Pw, DT)
            if self.clay.p: self.clay.consume(P, DT)
            self.heat.add_friction(Pw[Pw[:, 3] > FRICTION_MIN], DT)
        self.ice.consume(P if prs else np.zeros((0, 18)), DT)   # 개체 무게는 접촉 쌍이 없어도 싣는다
        self.bonds.consume(P if prs else np.zeros((0, 18)), DT)
        if self.nature.roots or self.nature.detached: self.nature.watch()
        self.t_mod['shape_events'] = self.t_mod.get('shape_events', 0.0) + time.perf_counter() - t0
        t0 = time.perf_counter()
        if self.agents: self.acoustics.step(self.clock.tick, self.voice_in, np.concatenate(imp) if imp else ())
        self.voice_in = None
        self.t_mod['sound'] = self.t_mod.get('sound', 0.0) + time.perf_counter() - t0
        self.core.clear_push()                                           # 시험 하중(push)은 이 제어 틱 동안만
        if self.animals.a: self.animals.step(PERIODS['control'] * DT)   # 다음 제어 틱의 걷는 힘(push)을 건다
        if self.bindings: self._watch_bindings()
        if ph.dead.any(): self._corpses()                                       # 죽어 다 쓰러진 개체는 사체 물체가 된다(B BP6)
        if self.arrivals and self.clock.tick % 500 == 0: self._arrive()          # 보충(A135): 1초마다 빈자리를 본다
        if self.agents: self.follow_agents()                                     # 창이 개체를 따라간다(A79·A84, 제어 틱마다: 창 밖으로 나간 뒤 10 ms 안에 땅이 생긴다)
        if self.clock.tick % PERIODS['ledger'] == 0: self.ledger.check_closed(); self.air.check(); self.water.check()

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
                  inputs=self.inputs, pending=self.pending, cutting=self.cutting.state(),
                  heat=self.heat.state(), fire=self.fire.state(), fracture=self.fracture.state(), marks=self.marks.state(), animals=self.animals.state(), clay=self.clay.state(), air_args=self.air_args, air=self.air.state(), colors=dict(self.fire.colors), bindings=self.bindings, sticks=self.sticks, gaze=getattr(self, 'gaze', np.zeros(0)).copy(), gaze_yaw=self.gaze_yaw.copy(), head_turn=self.head_turn, posture=self.posture.copy(), torso_shape=list(self.torso_shape), people=[dict(p) for p in self.people], person_of=list(self.person_of), birth=(self.birth, self.birth_delay_s, list(self.arrivals)), acoustics=self.acoustics.state(), water=self.water.state(), plants=self.plants.state(), food=self.food.state(), phase=self.phase.state(), wear=self.wear.state(), dig=self.dig.state(), ice=self.ice.state(), bonds=self.bonds.state(), nature=self.nature.state(), predators=self.predators.state(), bodywater=self.bodywater.state(), physio=self.physio.state(), chunks=self.chunks.state(), climate=self.climate, detail_chunk=self.detail_chunk, frozen=self.frozen, side={c: dict(body=sd['body'], H=sd['H'], origin=sd['origin'], home=sd['home']) for c, sd in self.side.items()}, dormant={ij: dict(water=d['water'].state(), H=d['H'], origin=d['origin'], names=self._dormant_names(ij)) for ij, d in self.dormant.items()})
        return pickle.dumps(dict(core=self.core.save(), py=py), protocol=5)

    @classmethod
    def restore(cls, blob, threads=8):
        d = pickle.loads(blob); py = d['py']
        if py['version'] != SNAPSHOT_VERSION: raise ValueError('snapshot version mismatch')
        w = cls(py['seed'], threads, hull_radius=py['hull_radius'], linear_cast=py['linear_cast'], air=py['air_args'], climate=py['climate'], detail_chunk=py['detail_chunk'], physio_rate=py['physio'].get('rate', 1.0), _core_world=_core.World.restore(d['core'], threads))
        w.clock.tick = py['tick']; w.ledger.load(py['ledger']); w.geom.parts = py['geom']; w.objects = py['objects']; w.agents = py['agents']
        w.body_obj = {o['body']: k for k, o in w.objects.items()}; w.terrain_body = py['terrain_body']; w.H = py['H']
        w.terrain_tris = terrain_truth(w.core, w.terrain_body, np.linspace(-terrain.HALF, terrain.HALF, terrain.N), w.origin)[0]
        w.rng.bit_generator.state = py['rng']; w.inputs = list(py['inputs']); w.pending = list(py['pending'])
        for k, o in w.objects.items():
            if o['body'] is not None: w._index(k)
        w.bindings = dict(py['bindings']); w.sticks = dict(py.get('sticks', {})); w.gaze = np.asarray(py.get('gaze', np.zeros(len(w.agents))), float).copy(); w.gaze_yaw = np.asarray(py.get('gaze_yaw', np.zeros(len(w.agents))), float).copy(); w.head_turn = bool(py.get('head_turn', False)); w.posture = py['posture'].copy(); w.torso_shape = list(py['torso_shape']); w.people = [dict(p) for p in py['people']]; w.person_of = list(py['person_of']); w.birth, w.birth_delay_s, w.arrivals = py['birth'][0], py['birth'][1], list(py['birth'][2]); w.corpses = [(p['died'], -1, p['corpse']) for p in w.people if p.get('corpse') is not None]; w.squatting = any(s is not None for s in w.torso_shape) or any(w.core.squat_depth(k) for k in range(len(w.agents))); w.acoustics.load(py['acoustics']); w.cutting.load(py['cutting']); w.fracture.load(py.get('fracture')); w.marks.load(py.get('marks')); w.animals.load(py.get('animals')); w.clay.load(py.get('clay')); w.heat.load(py['heat']); w.fire.load(py['fire']); w.fire.colors = dict(py['colors'])
        from ..f_fluids.air import Air
        w.air = Air(_Dummy(), **py['air_args']); w.air.w = w; w.air.load(py['air'])   # 격자 모양만 새로, 값과 장부 계정은 스냅숏에서
        from ..f_fluids.water import Water
        w.water = Water(w); w.water.load(py['water'])      # 장부 계정은 이미 있다(열지 않는다)
        from ..f_fluids.wading import BodyWater
        w.bodywater = BodyWater(w)
        w.plants.load(py['plants']); w.food.load(py.get('food')); w.phase.load(py.get('phase')); w.wear.load(py.get('wear')); w.dig.load(py.get('dig')); w.ice.load(py.get('ice')); w.bonds.load(py.get('bonds')); w.nature.load(py.get('nature')); w.predators.load(py.get('predators')); w.bodywater.load(py.get('bodywater'))
        from ..b_body.physiology import Physiology, PERIOD as P_PHYSIO
        w.physio = Physiology(w); w.periodic_core.append((P_PHYSIO, w.physio.tick)); w.physio.load(py['physio'])
        from .nature import stream_segments
        w.relief = w.nature.enabled; w.streams = stream_segments(w.seed) if w.nature.enabled else None   # Chunks(w)는 아래에서 relief를 읽는다
        from .chunks import Chunks
        w.chunks = Chunks(w); w.chunks.load(py['chunks']); w.frozen = dict(py.get('frozen', {}))
        for ij, d in py.get('dormant', {}).items():                       # 보관 청크: 같은 계정 이름으로 물 모듈을 다시 만든다
            wat = Water(w, H=d['H'], origin=d['origin']); wat.surf.ACCOUNT, wat.soil.ACCOUNT, wat.soil.N_ACCOUNT = d['names']; wat.soil.dormant = True
            wat.load(d['water']); w.dormant[ij] = dict(water=wat, H=d['H'], origin=np.asarray(d['origin']))
        for c, sd in py.get('side', {}).items():
            T = terrain_truth(w.core, sd['body'], np.linspace(-terrain.HALF, terrain.HALF, terrain.N), sd['origin'])[0]
            w.side[c] = dict(sd, tris=T)
        return w

    def state_hash(self):
        """비트 비교용: 모든 몸체의 배정밀도 자세·속도 + 장부."""
        import hashlib
        h = hashlib.sha256(self.core.poses64(np.array(self.core.ids(), np.uint32)).tobytes())
        h.update(self.ledger.v[:len(self.ledger.names)].tobytes()); h.update(str(self.clock.tick).encode())
        return h.hexdigest()
