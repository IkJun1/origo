"""렌더 전용 SAPIEN 장면(렌더·관찰자 프로세스가 같이 쓴다). 메시는 Jolt 충돌 형상의 삼각형(보이는 것 = 부딪히는 것, A2)."""
import numpy as np

TILE = 16.0
BATCH = 16          # 한 렌더 메시에 묶는 타일 수 상한
WATER_RGB = (0.22, 0.33, 0.42)
ICE_RGB = (0.82, 0.88, 0.94)          # 재료 ice의 색
SNOW_RGB = (0.93, 0.94, 0.96)


def tri_mesh(sapien, tris, mat):
    V = np.ascontiguousarray(tris.reshape(-1, 3), np.float32); F = np.arange(len(V), dtype=np.uint32).reshape(-1, 3)
    n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]); n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-20
    return sapien.render.RenderShapeTriangleMesh(V, F, np.repeat(n, 3, 0).astype(np.float32), np.zeros((len(V), 2), np.float32), mat)


def quat_mat(q):
    w, x, y, z = q.T
    return np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y), 2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x),
                     2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)], -1).reshape(-1, 3, 3)


class RenderScene:
    """칸(slot)마다 물체를 따로 그리거나(깨어 있음, 갓 잠듦), 16 m 타일의 정적 메시에 묶는다(4.2절). 칸 상태는 배열로 둔다."""

    def __init__(self, pkg, n_slots, shadows=False, shadow_map=4096):
        """shadows: 해 그림자(관찰자 화면, 개체 눈 렌더). 그림자 범위는 `aim`으로 옮긴 점 둘레 ±40 m(밖은 그늘로 그려진다)."""
        import sapien
        self.sapien = sapien
        self.scene = sapien.Scene()
        self.scene.set_ambient_light([0.3, 0.3, 0.3]); self.sun = self.scene.add_directional_light([1, 0, 0], [1, 1, 1], shadow=shadows, shadow_scale=40.0, shadow_near=-60.0, shadow_far=60.0, shadow_map_size=shadow_map); self.sun_at = [0.0, 0.0, 0.0]
        self.sun.set_local_pose(sapien.Pose([0, 0, 0], sapien.math.shortest_rotation([1, 0, 0], [0.3, 0.2, -1])))   # 방향은 local 자세에만 둔다(add_directional_light는 엔티티를 돌려 set_sun의 local 회전과 겹쳤다: 해가 위를 비췄다)
        if pkg.get('sun') is not None: self.set_sun(pkg['sun'])
        self.mats = {}; self.color = pkg.get('colors', {}); self.mat = self.material(pkg.get('terrain_color', (0.40, 0.33, 0.25)))
        self.terrain_ents = []
        if pkg.get('terrain_bins'): self.set_terrain(pkg['terrain_bins'])   # 풀 덮임 색 단계(자연 세계, A96 시각 프록시)
        else: self.terrain_ents = [self.add_static(pkg['terrain'])]
        for t, rgb in pkg.get('far') or []: self.add_static(np.asarray(t, np.float32), self.material(rgb))   # 먼 경치(집계 청크 높이, 2 m 아래)
        self.sky = None
        if pkg.get('sky'): self.sky = self._sky_dome(); self.set_sun(pkg['sun']) if pkg.get('sun') is not None else None
        self.tris = {}; self.mesh_rev = np.full(n_slots, -1, np.int64)
        self.known = np.zeros(n_slots, bool); self.free_ = np.zeros(n_slots, bool); self.tile_of = {}   # slot -> 타일 열쇠
        self.ent = {}; self.asleep = np.zeros(n_slots, bool)
        self.tiles = {}; self.rebuilds = 0; self.dirty = set()   # tiles: 열쇠 -> (칸 집합, 쓰지 않음)
        self.batches = {}; self.batch_of = {}; self.next_batch = 0
        self.marks = dict(pkg.get('marks', {}))                        # 칸 -> [(흔적 삼각형(몸체 좌표), 색)] (M02 확장)
        for s, (rev, t) in pkg['meshes'].items(): self.set_mesh(s, rev, t)
        self.water = None; self.set_water(pkg.get('water')); self.ice = None; self.set_ice(pkg.get('ice')); self.snow = None; self.set_snow(pkg.get('snow'))

    def material(self, rgb):
        rgb = tuple(float(c) for c in rgb)
        if rgb not in self.mats: self.mats[rgb] = self.sapien.render.RenderMaterial(base_color=[*rgb, 1.0])
        return self.mats[rgb]

    def add_static(self, tris, mat=None):
        rb = self.sapien.render.RenderBodyComponent(); rb.attach(tri_mesh(self.sapien, tris, mat or self.mat))
        e = self.sapien.Entity(); e.add_component(rb); self.scene.add_entity(e); return e

    def set_mesh(self, s, rev, tris, color=None):
        """새 칸 또는 새 revision: 따로 그리는 칸으로 둔다(타일에 있었으면 뺀다)."""
        self.remove(s)
        if color is not None: self.color[s] = tuple(color)
        self.tris[s] = tris; self.mesh_rev[s] = rev; self.known[s] = True
        self.make_free(s)

    def apply(self, m):
        """물리 프로세스의 장면 메시지 하나: ('mesh', 칸, rev, 삼각형, 색) ('remove', 칸) ('color', 칸, 색) ('water', 삼각형) ('ice_sheet', 삼각형) ('snow', 삼각형) ('terrain', [(삼각형, 색)]). 모르는 것이면 False."""
        if m[0] == 'mesh': self.set_mesh(*m[1:])
        elif m[0] == 'remove': self.remove(m[1])
        elif m[0] == 'color': self.set_color(m[1], m[2])
        elif m[0] == 'water': self.set_water(m[1])
        elif m[0] == 'terrain': self.set_terrain(m[1])
        elif m[0] == 'ice_sheet': self.set_ice(m[1])
        elif m[0] == 'snow': self.set_snow(m[1])
        elif m[0] == 'marks': self.set_marks(m[1], m[2])
        elif m[0] == 'sun': self.set_sun(m[1])
        else: return False
        return True

    def _sky_dome(self, R=5000.0, n=24):
        """하늘(관찰자의 먼 시야): 안쪽을 보는 반구, 스스로 빛나는 색(해 조명 세기에 따라 set_sun이 바꾼다)."""
        th = np.linspace(0, np.pi / 2, n // 2 + 1); ph = np.linspace(0, 2 * np.pi, n + 1)
        P = np.array([[[R * np.cos(t) * np.cos(p), R * np.cos(t) * np.sin(p), R * np.sin(t) - 200.0] for p in ph] for t in th])
        a, b, c, d = P[:-1, :-1], P[:-1, 1:], P[1:, :-1], P[1:, 1:]
        T = np.concatenate([np.concatenate([a, e, b], -1).reshape(-1, 9) for e in [d]] + [np.concatenate([a, c, d], -1).reshape(-1, 9)]).astype(np.float32)
        self.sky_mat = self.sapien.render.RenderMaterial(emission=[0.55, 0.7, 0.9, 1.0], base_color=[0, 0, 0, 1])
        return self.add_static(T, self.sky_mat)

    def aim(self, p):
        """그림자 범위의 가운데를 p로 옮긴다(평행광이라 비추는 방향은 그대로)."""
        self.sun_at = [float(x) for x in p[:3]]; q = self.sun.get_local_pose().q; self.sun.set_local_pose(self.sapien.Pose(self.sun_at, q))

    def set_sun(self, L):
        """해 조명(O03, Sky.light): 해 쪽 방향 dir의 반대로 비추는 평행광(세기 sun)과 하늘 주변광(sky). 해가 지면 평행광 0."""
        d = -np.asarray(L['dir'], float) if L['sun'] > 0 else np.array([0.0, 0.0, -1.0]); d /= np.linalg.norm(d)
        a = np.cross([1.0, 0, 0], d); sn = np.linalg.norm(a); ang = np.arctan2(sn, d[0])             # SAPIEN 평행광은 몸 x축으로 비춘다
        a = a / sn if sn > 1e-9 else np.array([0, 0, 1.0])
        self.sun.set_local_pose(self.sapien.Pose(self.sun_at, [np.cos(ang / 2), *(np.sin(ang / 2) * a)]))
        self.sun.set_color([L['sun']] * 3); self.scene.set_ambient_light([L['sky']] * 3); self.light = dict(L)
        if getattr(self, 'sky', None) is not None:
            k = float(np.clip(L['sky'] / 0.33, 0.05, 1.2)); self.sky_mat.set_emission([0.55 * k, 0.70 * k, 0.92 * k, 1.0])

    def set_water(self, tris):
        """지표수 수면(물 모듈이 보낸 세계 좌표 삼각형). 없으면 지운다."""
        if self.water is not None: self.scene.remove_entity(self.water); self.water = None
        if tris is not None and len(tris): self.water = self.add_static(np.asarray(tris, np.float32), self.material(WATER_RGB))

    def set_ice(self, tris):
        """언 못·그릇의 얼음 윗면(A91). 없으면 지운다."""
        if self.ice is not None: self.scene.remove_entity(self.ice); self.ice = None
        if tris is not None and len(tris): self.ice = self.add_static(np.asarray(tris, np.float32), self.material(ICE_RGB))

    def set_terrain(self, bins):
        """지형만 바꾼다(파기 뒤): [(삼각형, 색)]."""
        for e in self.terrain_ents: self.scene.remove_entity(e)
        self.terrain_ents = [self.add_static(np.asarray(t, np.float32), self.material(rgb)) for t, rgb in bins]

    def set_snow(self, tris):
        """쌓인 눈 윗면(A92). 없으면 지운다."""
        if self.snow is not None: self.scene.remove_entity(self.snow); self.snow = None
        if tris is not None and len(tris): self.snow = self.add_static(np.asarray(tris, np.float32), self.material(SNOW_RGB))

    def set_color(self, s, rgb):
        """시각 물성 변화(탄화 등): 그 칸을 새 색으로 다시 그린다(타일에 있었으면 뺀다)."""
        self.color[s] = tuple(rgb)
        if not self.known[s]: return
        if s in self.tile_of: key = self.tile_of.pop(s); self.tiles[key][0].discard(s); self.dirty.add(key)
        if s in self.ent: self.scene.remove_entity(self.ent.pop(s))
        self.make_free(s)

    def set_marks(self, s, marks):
        """표면 흔적이 바뀐 칸: 따로 그리는 칸으로 다시 만든다(타일에 있었으면 뺀다)."""
        self.marks[s] = marks
        if not self.known[s]: return
        if s in self.tile_of: key = self.tile_of.pop(s); self.tiles[key][0].discard(s); self.dirty.add(key)
        if s in self.ent: self.scene.remove_entity(self.ent.pop(s))
        self.make_free(s)

    def remove(self, s):
        """지운 몸체의 칸(조각이 분진이 됨, 다 탐)."""
        if s in self.tile_of: key = self.tile_of.pop(s); self.tiles[key][0].discard(s); self.dirty.add(key)   # 다음 update에서 타일을 다시 만든다
        if s in self.ent: self.scene.remove_entity(self.ent.pop(s))
        self.known[s] = False; self.free_[s] = False

    def make_free(self, s):
        rb = self.sapien.render.RenderBodyComponent(); rb.attach(tri_mesh(self.sapien, self.tris[s], self.material(self.color.get(s, (0.5, 0.47, 0.44)))))
        for t, c in self.marks.get(s, []): rb.attach(tri_mesh(self.sapien, t, self.material(c)))      # 흔적 띠는 같은 몸체에 붙어 함께 움직인다
        e = self.sapien.Entity(); e.add_component(rb); self.scene.add_entity(e)
        self.ent[s] = e; self.free_[s] = True

    def rebuild(self, keys, P, batch=BATCH):
        """바뀐 타일들을 한 번에 다시 만든다. 새 렌더 메시 하나에 약 1.1 ms가 고정으로 들어서(12절 7) 타일마다 메시를 만들지 않고
        한 프레임의 바뀐 타일(과 그 타일이 들어 있던 묶음의 타일)을 BATCH개씩 묶어 색마다 메시 하나로 만든다."""
        affected = set(keys)
        for k in keys:
            if k in self.batch_of: affected |= self.batches[self.batch_of[k]][0]
        for bid in {self.batch_of[k] for k in affected if k in self.batch_of}:
            for e in self.batches.pop(bid)[1]: self.scene.remove_entity(e)
        for k in affected: self.batch_of.pop(k, None)
        order = sorted(k for k in affected if self.tiles.get(k, (set(),))[0])
        for i in range(0, len(order), batch):
            group = order[i:i + batch]; ms = np.array(sorted(s for k in group for s in self.tiles[k][0]))
            cols = {}
            for s_ in ms: cols.setdefault(self.color.get(int(s_), (0.5, 0.47, 0.44)), []).append((s_, self.tris[int(s_)]))
            for s_ in ms:
                for t, c in self.marks.get(int(s_), []): cols.setdefault(tuple(c), []).append((s_, t))     # 흔적도 색마다 묶는다
            ents = []
            for c, items in sorted(cols.items()):
                ss = np.array([x for x, _ in items]); T = [t for _, t in items]; n = np.array([len(t) for t in T])
                R = np.repeat(quat_mat(P[ss, 3:7].astype(float)), n, 0); X = np.repeat(P[ss, :3], n, 0)
                tris = np.einsum('nij,nkj->nki', R, np.concatenate(T)) + X[:, None, :]          # 한 번의 벡터 연산으로 변환
                ents.append(self.add_static(tris.astype(np.float32), self.material(c)))
            self.batches[self.next_batch] = (set(group), ents)
            for k in group: self.batch_of[k] = self.next_batch
            self.next_batch += 1
        self.rebuilds += len(affected)

    def update(self, P, rev, active, merge_now):
        """한 프레임: revision 확인, 타일에서 빼기(깨어남), 1초마다 편입(잠듦), 따로 그리는 칸의 자세. 바뀐 타일 수를 돌려준다."""
        k = self.known
        if (rev[k] > self.mesh_rev[k]).any(): raise RuntimeError('stale mesh')        # 낡은 형상을 그리지 않는다: 프레임이 가진 메시보다 새 판이면 메시를 기다린다
        # 메시가 프레임보다 새 판이면(물리가 형상을 바꿔 메시를 먼저 보냈고 렌더가 그 전 프레임을 늦게 읽음) 새 형상을 그 프레임 자세에 그린다:
        # 전에는 이때도 메시를 기다려 물리(렌더가 프레임을 가져가길 기다림)와 서로 멈췄다(눕기는 1초 동안 몸통 형상을 매 틱 바꾼다)
        act = active.astype(bool)
        dirty = self.dirty; self.dirty = set(); merged = set()
        for s in np.nonzero(k & ~self.free_ & act)[0]:                                 # 깨어난 칸: 타일에서 뺀다
            key = self.tile_of.pop(int(s)); self.tiles[key][0].discard(int(s)); dirty.add(key); self.make_free(int(s))
        self.asleep = k & self.free_ & ~act
        if merge_now:                                                                  # 잠든 칸: 모의 1초마다 편입
            for s in np.nonzero(self.asleep)[0]:
                s = int(s); key = (int(np.floor(P[s, 0] / TILE)), int(np.floor(P[s, 1] / TILE)))
                self.scene.remove_entity(self.ent.pop(s)); self.free_[s] = False
                self.tiles.setdefault(key, (set(), []))[0].add(s); self.tile_of[s] = key; merged.add(key)
        if dirty: self.rebuild(dirty, P)                                              # 깨어남: 같은 프레임의 타일을 묶어서
        if merged - dirty: self.rebuild(merged - dirty, P, batch=1)                    # 잠듦 편입: 타일마다(1초에 한 번)
        dirty |= merged
        sp = self.sapien.Pose
        for s in np.nonzero(self.free_ & (act | self.asleep))[0]:
            self.ent[int(s)].set_pose(sp(P[s, :3], P[s, 3:7]))
        return len(dirty)
